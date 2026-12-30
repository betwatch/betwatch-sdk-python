from __future__ import annotations

import asyncio
import random
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from typing import Any, TypeVar
from urllib.parse import urlencode

import httpx

from ._base_client import (
    _MAX_BACKOFF_EXP,
    _MAX_RETRY_AFTER,
    _RETRYABLE_STATUS,
    DEFAULT_MAX_RETRIES,
    DEFAULT_STREAM_COMPRESSION,
    DEFAULT_STREAM_DEPTH,
    STREAM_READ_TIMEOUT,
    decode_model,
    default_headers,
    flatten,
    list_query,
    normalize_frames,
    parse_retry_after,
    raise_if_error,
    require_key,
    resolve_base_url,
    retry_after_seconds,
    safe_json,
    safe_json_bytes,
    should_retry_status,
    stream_headers_and_query,
    transport_retry_delay,
    validate_compression,
)
from ._exceptions import (
    APIConnectionError,
    APIDecodeError,
    APIStatusError,
    APITimeoutError,
    BootstrapFailedError,
    ResyncRequired,
    StreamDecodeError,
    UnexpectedRedirectError,
    error_for_status,
    is_retryable_code,
)
from ._progress import (
    DEFAULT_INTERVAL,
    AsyncBootstrapReporter,
    BootstrapReporter,
    ProgressCallback,
)
from ._ratelimit import RateLimit
from ._streaming import aiter_sse, frame_from_sse, iter_sse
from .resources.competitors import AsyncCompetitors, Competitors
from .resources.entrants import AsyncEntrants, Entrants
from .resources.events import AsyncEvents, Events
from .resources.meetings import AsyncMeetings, Meetings
from .resources.odds import AsyncOddsResource, OddsResource
from .resources.runners import AsyncRunners, Runners
from .resources.sources import AsyncSources, Sources
from .resources.venues import AsyncVenues, Venues
from .types.enums import (
    ErrorCodes,
    IncludeFlag,
    OddsDepth,
    RequestDividendPool,
    RequestMarket,
    ScopeSnapshotIncludeFlag,
    SnapshotMode,
    StreamCompression,
    StreamFrameKind,
)
from .types.scope import RacingScope
from .types.snapshot import EventSnapshot, ScopeSnapshot, StreamContinuation
from .types.stream import ReadyFrame, StreamFrame, SyncFrame, frame_name

_T = TypeVar("_T")

# The cursor is unusable and reconnecting with it would loop forever. Both
# codes are declared on `streamRacing` as 409, so either signal is sufficient
# on its own: the status is the contract's, the codes say which of the two
# happened. `tests/test_contract_spec.py` pins both against openapi.json.
RESYNC_STATUS = 409
RESYNC_CODES = frozenset({ErrorCodes.CURSOR_EXPIRED, ErrorCodes.CURSOR_SCOPE_CHANGED})

# A dropped bootstrap starts the whole snapshot again, so an unbounded retry
# is a hang rather than resilience: on a broad scope the snapshot can take
# longer to build than the connection survives, and it would loop forever.
MAX_BOOTSTRAP_RESTARTS = 3

# A `resync` is routine rather than exceptional: an ingestion worker
# restarting broadcasts one to every connected client. This budgets
# *consecutive* failures to re-bootstrap, and resets as soon as frames
# flow again, so a consumer running for a week does not die on its
# eighth ordinary resync.
MAX_CONSECUTIVE_RESYNCS = 8

_HEALTHY_UPTIME_SECONDS = 30.0


def _stream_backoff(attempt: int) -> float:
    """Full-jitter wait, 0-0.5s then doubling to 8s."""
    return random.random() * min(8.0, 0.5 * (2 ** min(attempt, _MAX_BACKOFF_EXP)))


def _resolve_timeout(timeout: float | httpx.Timeout | None) -> httpx.Timeout:
    if timeout is None:
        return httpx.Timeout(30.0, connect=10.0)
    if isinstance(timeout, (int, float)) and not isinstance(timeout, bool):
        return httpx.Timeout(float(timeout))
    if isinstance(timeout, httpx.Timeout):
        return timeout
    raise TypeError("timeout must be a float, httpx.Timeout, or None")


def _is_retryable_status_error(exc: APIStatusError) -> bool:
    if exc.retry_after is not None and exc.retry_after > _MAX_RETRY_AFTER:
        return False
    by_code = is_retryable_code(exc.code)
    if by_code is not None:
        return by_code
    return exc.status_code in _RETRYABLE_STATUS or exc.status_code >= 500


def _raise_stream_status_error(
    response: httpx.Response,
    cursor: str | None,
    raw: bytes,
) -> None:
    err = error_for_status(
        response.status_code,
        path="/v2/stream",
        body=safe_json_bytes(raw),
        request_id=response.headers.get("x-request-id") or None,
        trace_id=response.headers.get("x-trace-id") or None,
        retry_after=parse_retry_after(response),
        rate_limit=RateLimit.from_headers(response.headers),
    )
    if err.code is not None and (response.status_code == RESYNC_STATUS or err.code in RESYNC_CODES):
        raise ResyncRequired(cursor, err.code or "conflict") from err
    raise err


class _UseDefaultType:
    pass


_USE_DEFAULT = _UseDefaultType()


def _resolve_compress(
    compress: StreamCompression | None | _UseDefaultType,
    default: StreamCompression | None,
) -> StreamCompression | None:
    if isinstance(compress, _UseDefaultType):
        return default
    return compress


def _validate_stream_ok_headers(
    response: httpx.Response,
    cursor: str | None,
    compress: StreamCompression | None,
) -> None:
    if response.status_code == 204:
        raise APIDecodeError("/v2/stream", ValueError("unexpected empty 204 response"))
    content_type = response.headers.get("content-type")
    if content_type and "text/event-stream" not in content_type.lower():
        raise StreamDecodeError(None, cursor, f"unexpected Content-Type {content_type!r}")
    encoding = (response.headers.get("content-encoding") or "").strip().lower()
    if encoding and encoding != "identity":
        allowed = {compress} if compress is not None else {"zstd", "gzip", "deflate"}
        if encoding not in allowed:
            raise StreamDecodeError(None, cursor, f"unexpected Content-Encoding {encoding!r}")


def _resolve_follow_frames(
    continuation: StreamContinuation,
    frames: Sequence[StreamFrameKind] | StreamFrameKind | None,
) -> tuple[str, ...]:
    saved = tuple(continuation.frames)
    requested = normalize_frames(frames)
    if saved and requested:
        if not set(requested) <= set(saved):
            raise ValueError(
                "cannot widen frames on an existing continuation; take a fresh snapshot first"
            )
        return requested
    return requested or saved


def _resolve_follow_depth(
    continuation: StreamContinuation,
    depth: OddsDepth | None,
) -> OddsDepth:
    if depth is not None:
        return depth
    if continuation.depth == "full":
        return "full"
    if continuation.depth == "top":
        return "top"
    return DEFAULT_STREAM_DEPTH


class Stream:
    """Live `/v2/stream`. Use as a context manager.

    Transport disconnects reconnect with backoff and `Last-Event-ID`.
    HTTP, decode, and `resync` failures surface immediately.
    """

    def __init__(
        self,
        client: Betwatch,
        params: dict[str, Any],
        *,
        reconnect: bool,
        progress: ProgressCallback | None = None,
        progress_interval: float = DEFAULT_INTERVAL,
        compress: StreamCompression | None = None,
    ) -> None:
        self._client = client
        self._params = dict(params)
        self._reconnect = reconnect
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._response: httpx.Response | None = None
        self._attempt = 0
        self._connected_once = False
        self._yielded_provisional = False
        self.cursor: str | None = params.get("cursor")
        self.trace_id: str | None = None
        self._synced = False
        self._restarts = 0
        # Only a full snapshot has a bootstrap; a cursor resume is live at once.
        self._reporter = (
            BootstrapReporter(progress, interval=progress_interval)
            if progress is not None and params.get("snapshot") != "none"
            else None
        )

    @property
    def continuation(self) -> StreamContinuation | None:
        """A server-compatible position to persist and pass to ``follow()``.

        A full bootstrap is not resumable before ``sync``: frames before then
        would be lost on a reconnect, so expose no durable position yet.
        """
        if self.cursor is None or (self._params.get("snapshot") == "full" and not self._synced):
            return None
        return _stream_continuation(self._params, self.cursor)

    def _open(self) -> httpx.Response:
        extra, query = stream_headers_and_query(self._params, self.cursor, compress=self._compress)
        headers = extra if self._client._owns_client else {**self._client._headers, **extra}
        url = "/v2/stream" if self._client._owns_client else self._client.base_url + "/v2/stream"
        timeout = httpx.Timeout(STREAM_READ_TIMEOUT, connect=self._client._connect_timeout)
        request = self._client._raw.build_request(
            "GET",
            url,
            params=flatten(query),
            headers=headers,
            timeout=timeout,
        )
        if self._client._owns_client:
            response = self._client._raw.send(request, stream=True)
        else:
            response = self._client._raw.send(request, stream=True, follow_redirects=False)
        if 300 <= response.status_code < 400:
            location = response.headers.get("location")
            status_code = response.status_code
            response.close()
            raise UnexpectedRedirectError("/v2/stream", status_code, location)
        if response.status_code >= 400:
            try:
                raw = response.read()
                _raise_stream_status_error(response, self.cursor, raw)
            finally:
                response.close()
        try:
            _validate_stream_ok_headers(response, self.cursor, self._compress)
        except Exception:
            response.close()
            raise
        self.trace_id = response.headers.get("x-trace-id") or None
        # The stream declares the budget headers too, so a long-lived consumer
        # can see its remaining monthly quota without issuing a REST call.
        self._client.rate_limit = (
            RateLimit.from_headers(response.headers) or self._client.rate_limit
        )
        self._client.api_version = response.headers.get("x-api-version") or self._client.api_version
        self._connected_once = True
        return response

    def _open_with_retry(self, *, is_reconnect: bool = False) -> httpx.Response:
        initial_attempts = 0
        max_initial_retries = self._client.max_retries
        while True:
            try:
                return self._open()
            except (httpx.TransportError, httpx.DecodingError) as exc:
                if not self._reconnect or (
                    not is_reconnect and initial_attempts >= max_initial_retries
                ):
                    raise APIConnectionError("/v2/stream", exc) from exc
                wait = _stream_backoff(self._attempt)
            except APIStatusError as exc:
                if not (
                    self._reconnect
                    and _is_retryable_status_error(exc)
                    and (is_reconnect or initial_attempts < max_initial_retries)
                ):
                    raise
                wait = (
                    exc.retry_after
                    if exc.retry_after is not None
                    else transport_retry_delay(self._attempt)
                )
            if not is_reconnect:
                initial_attempts += 1
            self._attempt += 1
            time.sleep(wait)

    def _close_response(self) -> None:
        if self._response is not None:
            self._response.close()
            self._response = None

    def __enter__(self) -> Stream:
        self._response = self._open_with_retry(is_reconnect=False)
        if self._reporter is not None:
            self._reporter.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        if self._reporter is not None:
            self._reporter.stop()
        self._close_response()

    def __iter__(self) -> Iterator[StreamFrame]:
        try:
            while True:
                if self._response is None:
                    self._response = self._open_with_retry(is_reconnect=self._connected_once)
                if self._reporter is not None:
                    self._reporter.start()
                opening_cursor = self.cursor
                opened_at = time.monotonic()
                reconnecting = False
                try:
                    for sse in iter_sse(self._response.iter_bytes()):
                        try:
                            frame = frame_from_sse(sse)
                        except APIStatusError as exc:
                            is_committed = self._synced or self._params.get("snapshot") != "full"
                            if (
                                is_committed
                                and self._reconnect
                                and is_retryable_code(exc.code) is True
                            ):
                                if sse.id:
                                    self.cursor = sse.id
                                self._close_response()
                                wait = _stream_backoff(self._attempt)
                                self._attempt += 1
                                time.sleep(wait)
                                reconnecting = True
                                break
                            if not is_committed and self._reconnect:
                                if self._yielded_provisional:
                                    raise ResyncRequired(
                                        self.cursor, exc.code or "incomplete_snapshot"
                                    ) from exc
                                self._close_response()
                                self.cursor = None
                                self._restarts += 1
                                if self._reporter is not None:
                                    self._reporter.record_restart()
                                if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                                    raise BootstrapFailedError(
                                        self._restarts, self._params.get("sport")
                                    ) from exc
                                wait = _stream_backoff(self._attempt)
                                self._attempt += 1
                                time.sleep(wait)
                                reconnecting = True
                                break
                            raise
                        if sse.id is not None:
                            self.cursor = sse.id
                        if self._reporter is not None and frame is None and sse.event == "ping":
                            # Swallowed as data, but during a bootstrap a ping is
                            # the proof the connection is alive rather than hung.
                            self._reporter.record_ping()
                        if (
                            isinstance(frame, SyncFrame)
                            or (
                                sse.id is not None
                                and sse.id != opening_cursor
                                and not isinstance(frame, ReadyFrame)
                            )
                            or (time.monotonic() - opened_at >= _HEALTHY_UPTIME_SECONDS)
                        ):
                            self._attempt = 0
                        if frame is not None:
                            if self._reporter is not None:
                                if isinstance(frame, SyncFrame):
                                    self._reporter.stop(synced=True)
                                    self._reporter = None
                                elif not isinstance(frame, ReadyFrame):
                                    # `ready` is the connection opening, not
                                    # snapshot data — counting it would hide the
                                    # "nothing has arrived yet" state entirely.
                                    self._reporter.record(frame_name(frame))
                            if isinstance(frame, SyncFrame):
                                self._synced = True
                                self._yielded_provisional = False
                            elif (
                                not self._synced
                                and self._params.get("snapshot") == "full"
                                and not isinstance(frame, ReadyFrame)
                            ):
                                self._yielded_provisional = True
                            yield frame
                    if reconnecting:
                        continue
                    self._close_response()
                    if not self._reconnect:
                        return
                    if not self._synced and self._params.get("snapshot") == "full":
                        if self._yielded_provisional:
                            raise ResyncRequired(self.cursor, "incomplete_snapshot")
                        self.cursor = None
                        self._restarts += 1
                        if self._reporter is not None:
                            self._reporter.record_restart()
                        if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                            raise BootstrapFailedError(self._restarts, self._params.get("sport"))
                    wait = _stream_backoff(self._attempt)
                    self._attempt += 1
                    time.sleep(wait)
                    continue
                except ResyncRequired:
                    self.close()
                    raise
                except (httpx.TransportError, httpx.DecodingError) as exc:
                    self._close_response()
                    if not self._reconnect:
                        raise APIConnectionError("/v2/stream", exc) from exc
                    if not self._synced and self._params.get("snapshot") == "full":
                        if self._yielded_provisional:
                            raise ResyncRequired(self.cursor, "incomplete_snapshot") from exc
                        # No resumable position exists until `sync`, so the whole
                        # snapshot starts again.
                        self.cursor = None
                        self._restarts += 1
                        if self._reporter is not None:
                            self._reporter.record_restart()
                        if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                            raise BootstrapFailedError(
                                self._restarts, self._params.get("sport")
                            ) from exc
                    wait = _stream_backoff(self._attempt)
                    self._attempt += 1
                    time.sleep(wait)
                    continue
        except KeyboardInterrupt:
            raise
        finally:
            self.close()


class AsyncStream:
    def __init__(
        self,
        client: AsyncBetwatch,
        params: dict[str, Any],
        *,
        reconnect: bool,
        progress: ProgressCallback | None = None,
        progress_interval: float = DEFAULT_INTERVAL,
        compress: StreamCompression | None = None,
    ) -> None:
        self._client = client
        self._params = dict(params)
        self._reconnect = reconnect
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._response: httpx.Response | None = None
        self._attempt = 0
        self._connected_once = False
        self._yielded_provisional = False
        self.cursor: str | None = params.get("cursor")
        self.trace_id: str | None = None
        self._synced = False
        self._restarts = 0
        self._reporter = (
            AsyncBootstrapReporter(progress, interval=progress_interval)
            if progress is not None and params.get("snapshot") != "none"
            else None
        )

    @property
    def continuation(self) -> StreamContinuation | None:
        """A server-compatible position to persist and pass to ``follow()``."""
        if self.cursor is None or (self._params.get("snapshot") == "full" and not self._synced):
            return None
        return _stream_continuation(self._params, self.cursor)

    async def _open(self) -> httpx.Response:
        extra, query = stream_headers_and_query(self._params, self.cursor, compress=self._compress)
        headers = extra if self._client._owns_client else {**self._client._headers, **extra}
        url = "/v2/stream" if self._client._owns_client else self._client.base_url + "/v2/stream"
        timeout = httpx.Timeout(STREAM_READ_TIMEOUT, connect=self._client._connect_timeout)
        request = self._client._raw.build_request(
            "GET",
            url,
            params=flatten(query),
            headers=headers,
            timeout=timeout,
        )
        if self._client._owns_client:
            response = await self._client._raw.send(request, stream=True)
        else:
            response = await self._client._raw.send(request, stream=True, follow_redirects=False)
        if 300 <= response.status_code < 400:
            location = response.headers.get("location")
            status_code = response.status_code
            await response.aclose()
            raise UnexpectedRedirectError("/v2/stream", status_code, location)
        if response.status_code >= 400:
            try:
                raw = await response.aread()
                _raise_stream_status_error(response, self.cursor, raw)
            finally:
                await response.aclose()
        try:
            _validate_stream_ok_headers(response, self.cursor, self._compress)
        except Exception:
            await response.aclose()
            raise
        self.trace_id = response.headers.get("x-trace-id") or None
        # The stream declares the budget headers too, so a long-lived consumer
        # can see its remaining monthly quota without issuing a REST call.
        self._client.rate_limit = (
            RateLimit.from_headers(response.headers) or self._client.rate_limit
        )
        self._client.api_version = response.headers.get("x-api-version") or self._client.api_version
        self._connected_once = True
        return response

    async def _open_with_retry(self, *, is_reconnect: bool = False) -> httpx.Response:
        initial_attempts = 0
        max_initial_retries = self._client.max_retries
        while True:
            try:
                return await self._open()
            except (httpx.TransportError, httpx.DecodingError) as exc:
                if not self._reconnect or (
                    not is_reconnect and initial_attempts >= max_initial_retries
                ):
                    raise APIConnectionError("/v2/stream", exc) from exc
                wait = _stream_backoff(self._attempt)
            except APIStatusError as exc:
                if not (
                    self._reconnect
                    and _is_retryable_status_error(exc)
                    and (is_reconnect or initial_attempts < max_initial_retries)
                ):
                    raise
                wait = (
                    exc.retry_after
                    if exc.retry_after is not None
                    else transport_retry_delay(self._attempt)
                )
            if not is_reconnect:
                initial_attempts += 1
            self._attempt += 1
            await asyncio.sleep(wait)

    async def _close_response(self) -> None:
        if self._response is not None:
            await self._response.aclose()
            self._response = None

    async def __aenter__(self) -> AsyncStream:
        self._response = await self._open_with_retry(is_reconnect=False)
        if self._reporter is not None:
            self._reporter.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def close(self) -> None:
        if self._reporter is not None:
            self._reporter.stop()
        await self._close_response()

    async def __aiter__(self) -> AsyncIterator[StreamFrame]:
        try:
            while True:
                if self._response is None:
                    self._response = await self._open_with_retry(is_reconnect=self._connected_once)
                if self._reporter is not None:
                    self._reporter.start()
                opening_cursor = self.cursor
                opened_at = time.monotonic()
                reconnecting = False
                try:
                    async for sse in aiter_sse(self._response.aiter_bytes()):
                        try:
                            frame = frame_from_sse(sse)
                        except APIStatusError as exc:
                            is_committed = self._synced or self._params.get("snapshot") != "full"
                            if (
                                is_committed
                                and self._reconnect
                                and is_retryable_code(exc.code) is True
                            ):
                                if sse.id:
                                    self.cursor = sse.id
                                await self._close_response()
                                wait = _stream_backoff(self._attempt)
                                self._attempt += 1
                                await asyncio.sleep(wait)
                                reconnecting = True
                                break
                            if not is_committed and self._reconnect:
                                if self._yielded_provisional:
                                    raise ResyncRequired(
                                        self.cursor, exc.code or "incomplete_snapshot"
                                    ) from exc
                                await self._close_response()
                                self.cursor = None
                                self._restarts += 1
                                if self._reporter is not None:
                                    self._reporter.record_restart()
                                if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                                    raise BootstrapFailedError(
                                        self._restarts, self._params.get("sport")
                                    ) from exc
                                wait = _stream_backoff(self._attempt)
                                self._attempt += 1
                                await asyncio.sleep(wait)
                                reconnecting = True
                                break
                            raise
                        if sse.id is not None:
                            self.cursor = sse.id
                        if self._reporter is not None and frame is None and sse.event == "ping":
                            # Swallowed as data, but during a bootstrap a ping is
                            # the proof the connection is alive rather than hung.
                            self._reporter.record_ping()
                        if (
                            isinstance(frame, SyncFrame)
                            or (
                                sse.id is not None
                                and sse.id != opening_cursor
                                and not isinstance(frame, ReadyFrame)
                            )
                            or (time.monotonic() - opened_at >= _HEALTHY_UPTIME_SECONDS)
                        ):
                            self._attempt = 0
                        if frame is not None:
                            if self._reporter is not None:
                                if isinstance(frame, SyncFrame):
                                    self._reporter.stop(synced=True)
                                    self._reporter = None
                                elif not isinstance(frame, ReadyFrame):
                                    # `ready` is the connection opening, not
                                    # snapshot data — counting it would hide the
                                    # "nothing has arrived yet" state entirely.
                                    self._reporter.record(frame_name(frame))
                            if isinstance(frame, SyncFrame):
                                self._synced = True
                                self._yielded_provisional = False
                            elif (
                                not self._synced
                                and self._params.get("snapshot") == "full"
                                and not isinstance(frame, ReadyFrame)
                            ):
                                self._yielded_provisional = True
                            yield frame
                    if reconnecting:
                        continue
                    await self._close_response()
                    if not self._reconnect:
                        return
                    if not self._synced and self._params.get("snapshot") == "full":
                        if self._yielded_provisional:
                            raise ResyncRequired(self.cursor, "incomplete_snapshot")
                        self.cursor = None
                        self._restarts += 1
                        if self._reporter is not None:
                            self._reporter.record_restart()
                        if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                            raise BootstrapFailedError(self._restarts, self._params.get("sport"))
                    wait = _stream_backoff(self._attempt)
                    self._attempt += 1
                    await asyncio.sleep(wait)
                    continue
                except ResyncRequired:
                    await self.close()
                    raise
                except (httpx.TransportError, httpx.DecodingError) as exc:
                    await self._close_response()
                    if not self._reconnect:
                        raise APIConnectionError("/v2/stream", exc) from exc
                    if not self._synced and self._params.get("snapshot") == "full":
                        if self._yielded_provisional:
                            raise ResyncRequired(self.cursor, "incomplete_snapshot") from exc
                        self.cursor = None
                        self._restarts += 1
                        if self._reporter is not None:
                            self._reporter.record_restart()
                        if self._restarts > MAX_BOOTSTRAP_RESTARTS:
                            raise BootstrapFailedError(
                                self._restarts, self._params.get("sport")
                            ) from exc
                    wait = _stream_backoff(self._attempt)
                    self._attempt += 1
                    await asyncio.sleep(wait)
                    continue
        except (KeyboardInterrupt, asyncio.CancelledError):
            raise
        finally:
            await self.close()


class Watch:
    """Snapshot one event, then follow its stream. The usual agent workflow.

    ```python
    with client.watch(event_id) as live:
        print(live.snapshot.event.name)
        for frame in live:
            ...
    ```

    When `frames` omits `"odds"`, the initial snapshot's `odds` are not
    maintained on live frames. Pass `on_resync` to observe replacement
    snapshots after a server resync (e.g. to clear a `ChangeTracker` or
    rebind a local reference).
    """

    def __init__(
        self,
        client: Betwatch,
        event_id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[EventSnapshot], None] | None = None,
    ) -> None:
        self._client = client
        self._event_id = event_id
        self._source = source
        self._market = market
        self._outcome = outcome
        self._market_kind = market_kind
        self._main_only = main_only
        self._depth: OddsDepth = depth
        self._rollup = rollup
        self._pool: Sequence[RequestDividendPool] | RequestDividendPool | None = pool
        self._include: Sequence[IncludeFlag] | IncludeFlag | None = include
        self._frames = normalize_frames(frames)
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._reconnect = reconnect
        self._on_resync = on_resync
        self._snapshot: EventSnapshot | None = None
        self._stream: Stream | None = None
        self._start_cursor: str | None = None
        self._resyncs = 0

    @property
    def snapshot(self) -> EventSnapshot:
        """The current REST snapshot backing this watch."""
        if self._snapshot is None:
            raise RuntimeError("Watch must be used as a context manager")
        return self._snapshot

    @property
    def cursor(self) -> str | None:
        return self._stream.cursor if self._stream is not None else None

    @property
    def trace_id(self) -> str | None:
        return self._stream.trace_id if self._stream is not None else None

    @property
    def continuation(self) -> StreamContinuation | None:
        return self._stream.continuation if self._stream is not None else None

    def _open(self, resync_token: str | None = None) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        token = resync_token
        while True:
            snap = self._client.events.snapshot(
                self._event_id,
                source=self._source,
                market=self._market,
                outcome=self._outcome,
                market_kind=self._market_kind,
                main_only=self._main_only,
                depth=self._depth,
                rollup=self._rollup,
                pool=self._pool,
                include=self._include,
                resync_token=token,
            )
            stream = self._client.follow(
                snap,
                depth=self._depth,
                frames=self._frames or None,
                compress=self._compress,
                reconnect=self._reconnect,
            )
            try:
                stream.__enter__()
            except ResyncRequired as resync:
                stream.close()
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    time.sleep(_stream_backoff(self._resyncs - 1))
                token = resync.resync_token
                continue
            self._snapshot = snap
            self._stream = stream
            self._start_cursor = snap.stream.cursor
            return

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    def __enter__(self) -> Watch:
        self._open()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._stream is not None:
            self._stream.__exit__(*exc)
            self._stream = None

    def __iter__(self) -> Iterator[StreamFrame]:
        if self._stream is None:
            raise RuntimeError("Watch must be used as a context manager")
        while True:
            try:
                for frame in self._stream:
                    # Reset once replay commits (`sync`) or cursor advances past
                    # the bootstrap position (works on quiet `frames=event` streams
                    # via pings too, without resetting on `ready` alone).
                    if isinstance(frame, SyncFrame) or (
                        not isinstance(frame, ReadyFrame)
                        and self._stream.cursor is not None
                        and self._stream.cursor != self._start_cursor
                    ):
                        self._resyncs = 0
                    yield frame
                return
            except ResyncRequired as resync:
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    time.sleep(_stream_backoff(self._resyncs - 1))
                self._open(resync.resync_token)
                if self._on_resync is not None:
                    self._on_resync(self.snapshot)


class AsyncWatch:
    def __init__(
        self,
        client: AsyncBetwatch,
        event_id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[EventSnapshot], None] | None = None,
    ) -> None:
        self._client = client
        self._event_id = event_id
        self._source = source
        self._market = market
        self._outcome = outcome
        self._market_kind = market_kind
        self._main_only = main_only
        self._depth: OddsDepth = depth
        self._rollup = rollup
        self._pool: Sequence[RequestDividendPool] | RequestDividendPool | None = pool
        self._include: Sequence[IncludeFlag] | IncludeFlag | None = include
        self._frames = normalize_frames(frames)
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._reconnect = reconnect
        self._on_resync = on_resync
        self._snapshot: EventSnapshot | None = None
        self._stream: AsyncStream | None = None
        self._start_cursor: str | None = None
        self._resyncs = 0

    @property
    def snapshot(self) -> EventSnapshot:
        """The current REST snapshot backing this watch."""
        if self._snapshot is None:
            raise RuntimeError("AsyncWatch must be used as a context manager")
        return self._snapshot

    @property
    def cursor(self) -> str | None:
        return self._stream.cursor if self._stream is not None else None

    @property
    def trace_id(self) -> str | None:
        return self._stream.trace_id if self._stream is not None else None

    @property
    def continuation(self) -> StreamContinuation | None:
        return self._stream.continuation if self._stream is not None else None

    async def _open(self, resync_token: str | None = None) -> None:
        if self._stream is not None:
            await self._stream.close()
            self._stream = None
        token = resync_token
        while True:
            snap = await self._client.events.snapshot(
                self._event_id,
                source=self._source,
                market=self._market,
                outcome=self._outcome,
                market_kind=self._market_kind,
                main_only=self._main_only,
                depth=self._depth,
                rollup=self._rollup,
                pool=self._pool,
                include=self._include,
                resync_token=token,
            )
            stream = self._client.follow(
                snap,
                depth=self._depth,
                frames=self._frames or None,
                compress=self._compress,
                reconnect=self._reconnect,
            )
            try:
                await stream.__aenter__()
            except ResyncRequired as resync:
                await stream.close()
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    await asyncio.sleep(_stream_backoff(self._resyncs - 1))
                token = resync.resync_token
                continue
            self._snapshot = snap
            self._stream = stream
            self._start_cursor = snap.stream.cursor
            return

    async def close(self) -> None:
        if self._stream is not None:
            await self._stream.close()
            self._stream = None

    async def __aenter__(self) -> AsyncWatch:
        await self._open()
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._stream is not None:
            await self._stream.__aexit__(*exc)
            self._stream = None

    async def __aiter__(self) -> AsyncIterator[StreamFrame]:
        if self._stream is None:
            raise RuntimeError("AsyncWatch must be used as a context manager")
        while True:
            try:
                async for frame in self._stream:
                    if isinstance(frame, SyncFrame) or (
                        not isinstance(frame, ReadyFrame)
                        and self._stream.cursor is not None
                        and self._stream.cursor != self._start_cursor
                    ):
                        self._resyncs = 0
                    yield frame
                return
            except ResyncRequired as resync:
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    await asyncio.sleep(_stream_backoff(self._resyncs - 1))
                await self._open(resync.resync_token)
                if self._on_resync is not None:
                    self._on_resync(self.snapshot)


class ScopeWatch:
    """Snapshot every page of a scope, then follow its stream with automatic resync.

    ```python
    scope = RacingScope(sport="thoroughbred", country="au", market="win")
    with client.watch_scope(scope) as live:
        snap = live.snapshot
        for frame in live:
            snap.apply(frame)
    ```

    Pass `on_resync` to observe replacement `ScopeSnapshot`s whenever the server
    requests a resync (rebind your local `snap` reference and clear any
    `ChangeTracker`).
    """

    def __init__(
        self,
        client: Betwatch,
        scope: RacingScope,
        *,
        limit: int | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[ScopeSnapshot], None] | None = None,
    ) -> None:
        self._client = client
        self._scope = scope
        self._limit = limit
        self._depth: OddsDepth = depth
        self._rollup = rollup
        self._pool: Sequence[RequestDividendPool] | RequestDividendPool | None = pool
        self._include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = (
            include
        )
        self._frames = normalize_frames(frames)
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._reconnect = reconnect
        self._on_resync = on_resync
        self._snapshot: ScopeSnapshot | None = None
        self._stream: Stream | None = None
        self._start_cursor: str | None = None
        self._resyncs = 0

    @property
    def snapshot(self) -> ScopeSnapshot:
        """The current merged REST scope snapshot backing this watch."""
        if self._snapshot is None:
            raise RuntimeError("ScopeWatch must be used as a context manager")
        return self._snapshot

    @property
    def cursor(self) -> str | None:
        return self._stream.cursor if self._stream is not None else None

    @property
    def trace_id(self) -> str | None:
        return self._stream.trace_id if self._stream is not None else None

    @property
    def continuation(self) -> StreamContinuation | None:
        return self._stream.continuation if self._stream is not None else None

    def _open(self, resync_token: str | None = None) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None
        token = resync_token
        while True:
            snap = self._client.snapshot_all(
                self._scope,
                limit=self._limit,
                depth=self._depth,
                rollup=self._rollup,
                pool=self._pool,
                include=self._include,
                resync_token=token,
            )
            stream = self._client.follow(
                snap,
                depth=self._depth,
                frames=self._frames or None,
                compress=self._compress,
                reconnect=self._reconnect,
            )
            try:
                stream.__enter__()
            except ResyncRequired as resync:
                stream.close()
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    time.sleep(_stream_backoff(self._resyncs - 1))
                token = resync.resync_token
                continue
            self._snapshot = snap
            self._stream = stream
            self._start_cursor = snap.stream.cursor
            return

    def close(self) -> None:
        if self._stream is not None:
            self._stream.close()
            self._stream = None

    def __enter__(self) -> ScopeWatch:
        self._open()
        return self

    def __exit__(self, *exc: object) -> None:
        if self._stream is not None:
            self._stream.__exit__(*exc)
            self._stream = None

    def __iter__(self) -> Iterator[StreamFrame]:
        if self._stream is None:
            raise RuntimeError("ScopeWatch must be used as a context manager")
        while True:
            try:
                for frame in self._stream:
                    if isinstance(frame, SyncFrame) or (
                        not isinstance(frame, ReadyFrame)
                        and self._stream.cursor is not None
                        and self._stream.cursor != self._start_cursor
                    ):
                        self._resyncs = 0
                    yield frame
                return
            except ResyncRequired as resync:
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    time.sleep(_stream_backoff(self._resyncs - 1))
                self._open(resync.resync_token)
                if self._on_resync is not None:
                    self._on_resync(self.snapshot)


class AsyncScopeWatch:
    """Async twin of :class:`ScopeWatch`."""

    def __init__(
        self,
        client: AsyncBetwatch,
        scope: RacingScope,
        *,
        limit: int | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[ScopeSnapshot], None] | None = None,
    ) -> None:
        self._client = client
        self._scope = scope
        self._limit = limit
        self._depth: OddsDepth = depth
        self._rollup = rollup
        self._pool: Sequence[RequestDividendPool] | RequestDividendPool | None = pool
        self._include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = (
            include
        )
        self._frames = normalize_frames(frames)
        self._compress: StreamCompression | None = validate_compression(
            _resolve_compress(compress, client.stream_compression)
        )
        self._reconnect = reconnect
        self._on_resync = on_resync
        self._snapshot: ScopeSnapshot | None = None
        self._stream: AsyncStream | None = None
        self._start_cursor: str | None = None
        self._resyncs = 0

    @property
    def snapshot(self) -> ScopeSnapshot:
        """The current merged REST scope snapshot backing this watch."""
        if self._snapshot is None:
            raise RuntimeError("AsyncScopeWatch must be used as a context manager")
        return self._snapshot

    @property
    def cursor(self) -> str | None:
        return self._stream.cursor if self._stream is not None else None

    @property
    def trace_id(self) -> str | None:
        return self._stream.trace_id if self._stream is not None else None

    @property
    def continuation(self) -> StreamContinuation | None:
        return self._stream.continuation if self._stream is not None else None

    async def _open(self, resync_token: str | None = None) -> None:
        if self._stream is not None:
            await self._stream.close()
            self._stream = None
        token = resync_token
        while True:
            snap = await self._client.snapshot_all(
                self._scope,
                limit=self._limit,
                depth=self._depth,
                rollup=self._rollup,
                pool=self._pool,
                include=self._include,
                resync_token=token,
            )
            stream = self._client.follow(
                snap,
                depth=self._depth,
                frames=self._frames or None,
                compress=self._compress,
                reconnect=self._reconnect,
            )
            try:
                await stream.__aenter__()
            except ResyncRequired as resync:
                await stream.close()
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    await asyncio.sleep(_stream_backoff(self._resyncs - 1))
                token = resync.resync_token
                continue
            self._snapshot = snap
            self._stream = stream
            self._start_cursor = snap.stream.cursor
            return

    async def close(self) -> None:
        if self._stream is not None:
            await self._stream.close()
            self._stream = None

    async def __aenter__(self) -> AsyncScopeWatch:
        await self._open()
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._stream is not None:
            await self._stream.__aexit__(*exc)
            self._stream = None

    async def __aiter__(self) -> AsyncIterator[StreamFrame]:
        if self._stream is None:
            raise RuntimeError("AsyncScopeWatch must be used as a context manager")
        while True:
            try:
                async for frame in self._stream:
                    if isinstance(frame, SyncFrame) or (
                        not isinstance(frame, ReadyFrame)
                        and self._stream.cursor is not None
                        and self._stream.cursor != self._start_cursor
                    ):
                        self._resyncs = 0
                    yield frame
                return
            except ResyncRequired as resync:
                self._resyncs += 1
                if not self._reconnect or self._resyncs > MAX_CONSECUTIVE_RESYNCS:
                    raise
                if self._resyncs > 1:
                    await asyncio.sleep(_stream_backoff(self._resyncs - 1))
                await self._open(resync.resync_token)
                if self._on_resync is not None:
                    self._on_resync(self.snapshot)


def _continuation_scope(stream: StreamContinuation) -> RacingScope:
    return RacingScope._from_continuation(
        sport=stream.sport,
        country=stream.country,
        competition=stream.competition,
        meeting=stream.meeting,
        event=stream.event,
        venue=stream.venue,
        market=stream.market,
        outcome=stream.outcome,
        market_kind=stream.market_kind,
        main_only=stream.main_only,
        entrant=stream.entrant,
        source=stream.source,
        start_from=stream.start_from,
        start_to=stream.start_to,
    )


def _stream_continuation(params: Mapping[str, Any], cursor: str) -> StreamContinuation:
    def values(name: str) -> list[str]:
        value = params.get(name) or ()
        return list(value) if not isinstance(value, str) else [value]

    frames = values("frames")
    depth: OddsDepth | None = params.get("depth")
    rollup: float | None = params.get("rollup")
    main_only = bool(params.get("mainOnly"))
    continuation = StreamContinuation(
        cursor=cursor,
        event=values("event"),
        source=values("source"),
        sport=values("sport"),
        country=values("country"),
        competition=values("competition"),
        meeting=values("meeting"),
        venue=values("venue"),
        market=values("market"),
        outcome=values("outcome"),
        market_kind=values("marketKind"),
        main_only=main_only,
        entrant=values("entrant"),
        start_from=params.get("startFrom"),
        start_to=params.get("startTo"),
        depth=depth,
        rollup=rollup,
        frames=frames,
    )
    # The same request the server's `stream.url` names: scope, snapshot=none
    # and cursor, keys sorted (plus depth, rollup and SDK frame selection when set).
    query = {
        name: values(name)
        for name in (
            "sport",
            "country",
            "competition",
            "meeting",
            "venue",
            "market",
            "outcome",
            "marketKind",
            "entrant",
            "event",
            "source",
        )
    }
    if main_only:
        query["mainOnly"] = ["true"]
    if depth:
        query["depth"] = [depth]
    if rollup:
        query["rollup"] = [str(rollup)]
    if frames:
        query["frames"] = frames
    for name in ("startFrom", "startTo"):
        if params.get(name):
            query[name] = [params[name]]
    query["snapshot"] = ["none"]
    query["cursor"] = [cursor]
    continuation.url = "/v2/stream?" + urlencode(sorted(query.items()), doseq=True)
    return continuation


class Betwatch:
    """Sync client for the public `/v2` REST + SSE API.

    ```python
    with Betwatch() as client:                     # BETWATCH_API_KEY
        for event in client.events.list(limit=5):
            with client.watch(event.id) as live:
                for frame in live:
                    ...
    ```
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.BaseTransport | None = None,
        http_client: httpx.Client | None = None,
        stream_compression: StreamCompression | None = DEFAULT_STREAM_COMPRESSION,
    ) -> None:
        if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        if transport is not None and http_client is not None:
            raise ValueError("pass at most one of transport or http_client")
        self.api_key = require_key(api_key)
        self.base_url = resolve_base_url(base_url)
        self.max_retries = max_retries
        self.stream_compression: StreamCompression | None = validate_compression(stream_compression)
        self.rate_limit: RateLimit | None = None
        self.api_version: str | None = None
        self._headers = default_headers(self.api_key)
        resolved_timeout = _resolve_timeout(timeout)
        self._connect_timeout = (
            resolved_timeout.connect if resolved_timeout.connect is not None else 10.0
        )
        if http_client is not None:
            self._raw = http_client
            self._owns_client = False
        else:
            self._raw = httpx.Client(
                base_url=self.base_url,
                headers=self._headers,
                timeout=resolved_timeout,
                transport=transport,
                follow_redirects=False,
            )
            self._owns_client = True
        self.events = Events(self)
        self.odds = OddsResource(self)
        self.entrants = Entrants(self)
        self.meetings = Meetings(self)
        self.venues = Venues(self)
        self.competitors = Competitors(self)
        self.runners = Runners(self)
        self.sources = Sources(self)

    def __repr__(self) -> str:
        return f"Betwatch(base_url={self.base_url!r})"

    def close(self) -> None:
        if self._owns_client:
            self._raw.close()

    def __enter__(self) -> Betwatch:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def _get(self, path: str, params: Mapping[str, Any] | None, model: type[_T]) -> _T:
        query = flatten(params or {})
        for attempt in range(self.max_retries + 1):
            try:
                if self._owns_client:
                    response = self._raw.get(path, params=query)
                else:
                    response = self._raw.get(
                        self.base_url + path,
                        params=query,
                        headers=self._headers,
                        follow_redirects=False,
                    )
            except httpx.TimeoutException as exc:
                if attempt >= self.max_retries:
                    raise APITimeoutError(path, exc) from exc
                time.sleep(transport_retry_delay(attempt))
                continue
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise APIConnectionError(path, exc) from exc
                time.sleep(transport_retry_delay(attempt))
                continue
            self.rate_limit = RateLimit.from_headers(response.headers) or self.rate_limit
            self.api_version = response.headers.get("x-api-version") or self.api_version
            error_body = safe_json(response) if response.status_code >= 400 else None
            if attempt < self.max_retries and should_retry_status(response, body=error_body):
                retry_after = parse_retry_after(response)
                if retry_after is None or retry_after <= _MAX_RETRY_AFTER:
                    time.sleep(
                        retry_after
                        if retry_after is not None
                        else retry_after_seconds(response, attempt)
                    )
                    continue
            raise_if_error(response, path, body=error_body)
            return decode_model(path, response.content, model)
        raise AssertionError("unreachable request loop")

    def snapshot(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> ScopeSnapshot:
        """Current state for a page of events, plus the handoff to follow them.

        The way to start anything broader than one event:

        ```python
        scope = RacingScope(sport="thoroughbred", country="au")
        snap = client.snapshot(scope)
        with client.follow(snap) as live:
            ...
        ```

        Every page returns the same `stream.cursor`, captured before the first
        page was read, so paging to the end and then following cannot miss a
        change to an event read earlier — follow from any page. Page with
        `client.snapshot_page(after=snap.next)`.
        """
        return self._get(
            "/v2/events/snapshot",
            list_query(
                sport=scope.sport,
                country=scope.country,
                competition=scope.competition,
                meeting=scope.meeting,
                event=scope.event,
                venue=scope.venue,
                market=scope.market,
                outcome=scope.outcome,
                market_kind=scope.market_kind,
                main_only=scope.main_only or None,
                entrant=scope.entrant,
                source=scope.source,
                start_from=scope.start_from,
                start_to=scope.start_to,
                limit=limit,
                depth=depth,
                rollup=rollup,
                pool=pool,
                include=include,
            )
            | {"resyncToken": resync_token},
            ScopeSnapshot,
        )

    def snapshot_page(
        self, /, *, after: str | None = None, before: str | None = None
    ) -> ScopeSnapshot:
        """Fetch the next or previous page from a server-issued snapshot cursor.

        The cursor seals the original scope, default time window, and page
        size. Supplying a ``RacingScope`` or ``limit`` here would create a
        competing source of truth, so this method deliberately accepts only
        one page cursor.
        """
        if (after is None) == (before is None):
            raise ValueError("pass exactly one of after or before")
        return self._get(
            "/v2/events/snapshot", list_query(after=after, before=before), ScopeSnapshot
        )

    def snapshot_all(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> ScopeSnapshot:
        """Fetch every page of a scope snapshot and merge them into one `ScopeSnapshot`."""
        snap = self.snapshot(
            scope,
            limit=limit,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            resync_token=resync_token,
        )
        while snap.next:
            snap.merge(self.snapshot_page(after=snap.next))
        return snap

    def follow(
        self,
        source: EventSnapshot | ScopeSnapshot | StreamContinuation,
        *,
        depth: OddsDepth | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
    ) -> Stream:
        """Subscribe after a REST snapshot, from either kind.

        The server-issued continuation carries the cursor and filters, so the
        scope cannot drift between the read and subscription. Persist
        ``stream.continuation`` and pass it here to resume after a restart.
        Defaults to ``depth="top"`` (or ``continuation.depth`` when set); pass
        ``depth="full"`` for complete exchange ladders. ``rollup`` always comes
        from the snapshot, because changing it needs a fresh one.
        """
        continuation = source if isinstance(source, StreamContinuation) else source.stream
        effective_frames = _resolve_follow_frames(continuation, frames)
        effective_depth = _resolve_follow_depth(continuation, depth)
        if effective_depth == "top" and isinstance(source, (EventSnapshot, ScopeSnapshot)):
            source._trim_to_top_depth()
        params: dict[str, Any] = {
            "cursor": continuation.cursor,
            "snapshot": "none",
            "depth": effective_depth,
            **_continuation_scope(continuation)._stream_filters(),
        }
        if continuation.rollup:
            params["rollup"] = continuation.rollup
        if effective_frames:
            params["frames"] = effective_frames
        return Stream(
            self,
            params,
            reconnect=reconnect,
            compress=_resolve_compress(compress, self.stream_compression),
        )

    def watch(
        self,
        event_id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[EventSnapshot], None] | None = None,
    ) -> Watch:
        """Snapshot one event and follow its stream. Preferred agent entrypoint."""
        return Watch(
            self,
            event_id,
            source=source,
            market=market,
            outcome=outcome,
            market_kind=market_kind,
            main_only=main_only,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            frames=frames,
            compress=_resolve_compress(compress, self.stream_compression),
            reconnect=reconnect,
            on_resync=on_resync,
        )

    def watch_scope(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[ScopeSnapshot], None] | None = None,
    ) -> ScopeWatch:
        """Snapshot every page of `scope` and follow its live stream with automatic resync."""
        return ScopeWatch(
            self,
            scope,
            limit=limit,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            frames=frames,
            compress=_resolve_compress(compress, self.stream_compression),
            reconnect=reconnect,
            on_resync=on_resync,
        )

    def stream(
        self,
        scope: RacingScope,
        /,
        *,
        snapshot: SnapshotMode = "full",
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        progress: ProgressCallback | None = None,
        progress_interval: float = DEFAULT_INTERVAL,
    ) -> Stream:
        """Open `/v2/stream`. Prefer `watch()` or `follow(snapshot)`.

        Defaults to `depth="top"` for compact Betfair ticks; pass `depth="full"`
        when complete exchange ladders are needed. `rollup` joins exchange offers
        smaller than that amount (GBP for Betfair) to the next price.
        """
        effective_frames = normalize_frames(frames)
        params: dict[str, Any] = {
            "snapshot": snapshot,
            "depth": depth,
            "rollup": rollup,
            **scope._stream_filters(),
        }
        if effective_frames:
            params["frames"] = effective_frames
        return Stream(
            self,
            params,
            reconnect=reconnect,
            progress=progress,
            progress_interval=progress_interval,
            compress=_resolve_compress(compress, self.stream_compression),
        )


class AsyncBetwatch:
    """Async twin of `Betwatch`. Same resource tree and method names."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: float | httpx.Timeout | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
        transport: httpx.AsyncBaseTransport | None = None,
        http_client: httpx.AsyncClient | None = None,
        stream_compression: StreamCompression | None = DEFAULT_STREAM_COMPRESSION,
    ) -> None:
        if not isinstance(max_retries, int) or isinstance(max_retries, bool) or max_retries < 0:
            raise ValueError("max_retries must be a non-negative integer")
        if transport is not None and http_client is not None:
            raise ValueError("pass at most one of transport or http_client")
        self.api_key = require_key(api_key)
        self.base_url = resolve_base_url(base_url)
        self.max_retries = max_retries
        self.stream_compression: StreamCompression | None = validate_compression(stream_compression)
        self.rate_limit: RateLimit | None = None
        self.api_version: str | None = None
        self._headers = default_headers(self.api_key)
        resolved_timeout = _resolve_timeout(timeout)
        self._connect_timeout = (
            resolved_timeout.connect if resolved_timeout.connect is not None else 10.0
        )
        if http_client is not None:
            self._raw = http_client
            self._owns_client = False
        else:
            self._raw = httpx.AsyncClient(
                base_url=self.base_url,
                headers=self._headers,
                timeout=resolved_timeout,
                transport=transport,
                follow_redirects=False,
            )
            self._owns_client = True
        self.events = AsyncEvents(self)
        self.odds = AsyncOddsResource(self)
        self.entrants = AsyncEntrants(self)
        self.meetings = AsyncMeetings(self)
        self.venues = AsyncVenues(self)
        self.competitors = AsyncCompetitors(self)
        self.runners = AsyncRunners(self)
        self.sources = AsyncSources(self)

    def __repr__(self) -> str:
        return f"AsyncBetwatch(base_url={self.base_url!r})"

    async def close(self) -> None:
        if self._owns_client:
            await self._raw.aclose()

    async def __aenter__(self) -> AsyncBetwatch:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.close()

    async def _aget(self, path: str, params: Mapping[str, Any] | None, model: type[_T]) -> _T:
        query = flatten(params or {})
        for attempt in range(self.max_retries + 1):
            try:
                if self._owns_client:
                    response = await self._raw.get(path, params=query)
                else:
                    response = await self._raw.get(
                        self.base_url + path,
                        params=query,
                        headers=self._headers,
                        follow_redirects=False,
                    )
            except httpx.TimeoutException as exc:
                if attempt >= self.max_retries:
                    raise APITimeoutError(path, exc) from exc
                await asyncio.sleep(transport_retry_delay(attempt))
                continue
            except httpx.TransportError as exc:
                if attempt >= self.max_retries:
                    raise APIConnectionError(path, exc) from exc
                await asyncio.sleep(transport_retry_delay(attempt))
                continue
            self.rate_limit = RateLimit.from_headers(response.headers) or self.rate_limit
            self.api_version = response.headers.get("x-api-version") or self.api_version
            error_body = safe_json(response) if response.status_code >= 400 else None
            if attempt < self.max_retries and should_retry_status(response, body=error_body):
                retry_after = parse_retry_after(response)
                if retry_after is None or retry_after <= _MAX_RETRY_AFTER:
                    await asyncio.sleep(
                        retry_after
                        if retry_after is not None
                        else retry_after_seconds(response, attempt)
                    )
                    continue
            raise_if_error(response, path, body=error_body)
            return decode_model(path, response.content, model)
        raise AssertionError("unreachable request loop")

    async def snapshot(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> ScopeSnapshot:
        """Current state for a page of events, plus the handoff to follow them."""
        return await self._aget(
            "/v2/events/snapshot",
            list_query(
                sport=scope.sport,
                country=scope.country,
                competition=scope.competition,
                meeting=scope.meeting,
                event=scope.event,
                venue=scope.venue,
                market=scope.market,
                outcome=scope.outcome,
                market_kind=scope.market_kind,
                main_only=scope.main_only or None,
                entrant=scope.entrant,
                source=scope.source,
                start_from=scope.start_from,
                start_to=scope.start_to,
                limit=limit,
                depth=depth,
                rollup=rollup,
                pool=pool,
                include=include,
            )
            | {"resyncToken": resync_token},
            ScopeSnapshot,
        )

    async def snapshot_page(
        self, /, *, after: str | None = None, before: str | None = None
    ) -> ScopeSnapshot:
        """Fetch the next or previous sealed snapshot page."""
        if (after is None) == (before is None):
            raise ValueError("pass exactly one of after or before")
        return await self._aget(
            "/v2/events/snapshot", list_query(after=after, before=before), ScopeSnapshot
        )

    async def snapshot_all(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> ScopeSnapshot:
        """Fetch every page of a scope snapshot and merge them into one `ScopeSnapshot`."""
        snap = await self.snapshot(
            scope,
            limit=limit,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            resync_token=resync_token,
        )
        while snap.next:
            snap.merge(await self.snapshot_page(after=snap.next))
        return snap

    def follow(
        self,
        source: EventSnapshot | ScopeSnapshot | StreamContinuation,
        *,
        depth: OddsDepth | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
    ) -> AsyncStream:
        """Subscribe after a snapshot or server-issued continuation."""
        continuation = source if isinstance(source, StreamContinuation) else source.stream
        effective_frames = _resolve_follow_frames(continuation, frames)
        effective_depth = _resolve_follow_depth(continuation, depth)
        if effective_depth == "top" and isinstance(source, (EventSnapshot, ScopeSnapshot)):
            source._trim_to_top_depth()
        params: dict[str, Any] = {
            "cursor": continuation.cursor,
            "snapshot": "none",
            "depth": effective_depth,
            **_continuation_scope(continuation)._stream_filters(),
        }
        if continuation.rollup:
            params["rollup"] = continuation.rollup
        if effective_frames:
            params["frames"] = effective_frames
        return AsyncStream(
            self,
            params,
            reconnect=reconnect,
            compress=_resolve_compress(compress, self.stream_compression),
        )

    def watch(
        self,
        event_id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[EventSnapshot], None] | None = None,
    ) -> AsyncWatch:
        return AsyncWatch(
            self,
            event_id,
            source=source,
            market=market,
            outcome=outcome,
            market_kind=market_kind,
            main_only=main_only,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            frames=frames,
            compress=_resolve_compress(compress, self.stream_compression),
            reconnect=reconnect,
            on_resync=on_resync,
        )

    def watch_scope(
        self,
        scope: RacingScope,
        /,
        *,
        limit: int | None = None,
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[ScopeSnapshotIncludeFlag] | ScopeSnapshotIncludeFlag | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        on_resync: Callable[[ScopeSnapshot], None] | None = None,
    ) -> AsyncScopeWatch:
        """Async twin of :meth:`Betwatch.watch_scope`."""
        return AsyncScopeWatch(
            self,
            scope,
            limit=limit,
            depth=depth,
            rollup=rollup,
            pool=pool,
            include=include,
            frames=frames,
            compress=_resolve_compress(compress, self.stream_compression),
            reconnect=reconnect,
            on_resync=on_resync,
        )

    def stream(
        self,
        scope: RacingScope,
        /,
        *,
        snapshot: SnapshotMode = "full",
        depth: OddsDepth = DEFAULT_STREAM_DEPTH,
        rollup: float | None = None,
        frames: Sequence[StreamFrameKind] | StreamFrameKind | None = None,
        compress: StreamCompression | None | _UseDefaultType = _USE_DEFAULT,
        reconnect: bool = True,
        progress: ProgressCallback | None = None,
        progress_interval: float = DEFAULT_INTERVAL,
    ) -> AsyncStream:
        effective_frames = normalize_frames(frames)
        params: dict[str, Any] = {
            "snapshot": snapshot,
            "depth": depth,
            "rollup": rollup,
            **scope._stream_filters(),
        }
        if effective_frames:
            params["frames"] = effective_frames
        return AsyncStream(
            self,
            params,
            reconnect=reconnect,
            progress=progress,
            progress_interval=progress_interval,
            compress=_resolve_compress(compress, self.stream_compression),
        )
