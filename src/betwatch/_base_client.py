from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from datetime import datetime
from email.utils import parsedate_to_datetime
from random import random
from time import time
from typing import Any, TypeVar, cast
from urllib.parse import quote

import httpx
import httpx._decoders as _httpx_decoders
import msgspec

from .__about__ import __version__
from ._compat import decode_json
from ._exceptions import (
    APIDecodeError,
    APIKeyNotSetError,
    BetwatchError,
    CredentialInQueryError,
    UnexpectedRedirectError,
    error_for_status,
    is_retryable_code,
)
from ._ratelimit import RateLimit
from .types.common import as_sequence, format_time
from .types.enums import BudgetHeaders, OddsDepth, StreamCompression, StreamFrameKind

_T = TypeVar("_T")

DEFAULT_BASE_URL = "https://api-beta.betwatch.com"
DEFAULT_MAX_RETRIES = 2
DEFAULT_STREAM_DEPTH: OddsDepth = "top"
# A `snapshot=full` bootstrap can send nothing for 45s or more while the server
# hydrates — measured 23s, 35s and 46s of complete silence on a broad scope — so
# a 45s read timeout aborted healthy streams and restarted them from zero. This
# only has to outlast the silent window; keepalives arrive every ~15s once the
# server is emitting them.
STREAM_READ_TIMEOUT = 120.0
_MAX_RETRY_DELAY = 8.0
_MAX_RETRY_AFTER = 60.0
_MAX_BACKOFF_EXP = 5
_RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
_VALID_FRAME_KINDS = frozenset({"event", "market", "entrant", "odds", "coverage"})
_VALID_COMPRESSIONS = frozenset({"gzip", "zstd"})


def require_key(api_key: str | None) -> str:
    key = api_key or os.environ.get("BETWATCH_API_KEY")
    if not key:
        raise APIKeyNotSetError()
    return key


def resolve_base_url(base_url: str | None) -> str:
    return (base_url or os.environ.get("BETWATCH_API_URL") or DEFAULT_BASE_URL).rstrip("/")


def path_segment(value: str, *, name: str = "id") -> str:
    """Validate and percent-encode a single URL path segment."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return quote(value, safe="")


def normalize_frames(
    frames: Sequence[StreamFrameKind] | StreamFrameKind | None,
) -> tuple[StreamFrameKind, ...]:
    """Validate and deduplicate stream `frames` selections."""
    if frames is None:
        return ()
    raw = (frames,) if isinstance(frames, str) else tuple(frames)
    if not raw:
        raise ValueError("frames must not be empty; omit frames to receive all data frames")
    seen: list[StreamFrameKind] = []
    for item in raw:
        if not isinstance(item, str) or item not in _VALID_FRAME_KINDS:
            raise ValueError(
                f"invalid frames value {item!r} "
                "(expected one of: coverage, entrant, event, market, odds)"
            )
        if item not in seen:
            seen.append(cast(StreamFrameKind, item))
    return tuple(seen)


def validate_compression(compress: StreamCompression | None) -> StreamCompression | None:
    """Validate opt-in SSE wire compression and verify local decoder support."""
    if compress is None:
        return None
    if compress not in _VALID_COMPRESSIONS:
        raise ValueError(f"invalid compress value {compress!r} (expected 'gzip' or 'zstd')")
    if compress == "zstd" and "zstd" not in _httpx_decoders.SUPPORTED_DECODERS:
        raise BetwatchError(
            "compress='zstd' requires the 'zstandard' package. "
            "Install `zstandard`, or use compress='gzip'."
        )
    return compress


def flatten(params: Mapping[str, Any]) -> list[tuple[str, str | float | None]]:
    reject_credential_params(params)
    items: list[tuple[str, str | float | None]] = []
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, (list, tuple)):
            items.extend((key, str(item)) for item in value if item is not None)
        elif isinstance(value, bool):
            items.append((key, "true" if value else "false"))
        else:
            items.append((key, str(value)))
    return items


def safe_json_bytes(raw: bytes) -> Any:
    if not raw:
        return ""
    try:
        return msgspec.json.decode(raw)
    except msgspec.DecodeError:
        return raw.decode("utf-8", "replace")


def safe_json(response: httpx.Response) -> Any:
    raw = response.content
    if not raw:
        return ""
    try:
        return msgspec.json.decode(raw)
    except msgspec.DecodeError:
        return response.text


def decode_model(path: str, content: bytes, model: type[_T]) -> _T:
    try:
        return decode_json(content, model)
    except (msgspec.DecodeError, msgspec.ValidationError) as exc:
        raise APIDecodeError(path, exc) from exc


DEFAULT_STREAM_COMPRESSION: StreamCompression = "zstd"


def default_headers(api_key: str) -> dict[str, str]:
    return {
        "X-API-Key": api_key,
        "Accept": "application/json",
        "Accept-Encoding": "zstd, gzip",
        "User-Agent": f"betwatch-python/{__version__}",
    }


def stream_headers_and_query(
    params: Mapping[str, Any],
    cursor: str | None,
    *,
    compress: StreamCompression | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Build stream headers/query. A known cursor always becomes Last-Event-ID.

    Reconnects and REST-bootstrapped follows send snapshot=none so the server
    does not replay a full snapshot.
    """
    headers: dict[str, str] = {"Accept": "text/event-stream"}
    query = dict(params)
    if compress is not None:
        headers["Accept-Encoding"] = compress
        query["compress"] = compress
    if cursor:
        headers["Last-Event-ID"] = cursor
        query["snapshot"] = "none"
        query.pop("cursor", None)
    return headers, query


def parse_retry_after(response: httpx.Response) -> float | None:
    """The server's Retry-After in seconds, exactly as sent.

    Deliberately unbounded. On `quota_exceeded` the contract points this at the
    monthly reset, which can be weeks out — that is worth reporting to a caller
    deciding when to resume, even though nothing should ever sleep on it.
    """
    raw = response.headers.get(BudgetHeaders.RETRY_AFTER)
    if not raw:
        return None
    try:
        value = float(raw)
    except ValueError:
        try:
            value = parsedate_to_datetime(raw).timestamp() - time()
        except (TypeError, ValueError, OverflowError):
            return None
    return value if value > 0 else None


def transport_retry_delay(attempt: int) -> float:
    """Jittered exponential backoff for transient transport/status retries."""
    delay = min(0.5 * (2 ** min(attempt, _MAX_BACKOFF_EXP)), _MAX_RETRY_DELAY)
    return delay * (1 - 0.25 * random())


def retry_after_seconds(response: httpx.Response, attempt: int) -> float:
    """How long to actually wait before the next attempt, always bounded."""
    value = parse_retry_after(response)
    if value is not None and value <= _MAX_RETRY_AFTER:
        return value
    return transport_retry_delay(attempt)


def problem_code(response: httpx.Response, *, body: Any = None) -> str | None:
    decoded = safe_json(response) if body is None else body
    if isinstance(decoded, dict):
        code = decoded.get("code")
        if isinstance(code, str):
            return code
    return None


def should_retry_status(response: httpx.Response, *, body: Any = None) -> bool:
    """Retry on the problem `code`, falling back to the status.

    The status alone cannot decide this. 429 is `rate_limited` (wait it out),
    `quota_exceeded` (weeks away — fail fast) and `stream_limit` (close a
    connection instead); 409 is a cursor that needs a REST re-bootstrap rather
    than the same request again.
    """
    if response.status_code < 400:
        return False
    directive = response.headers.get("x-should-retry")
    if directive == "true":
        return True
    if directive == "false":
        return False
    by_code = is_retryable_code(problem_code(response, body=body))
    if by_code is not None:
        return by_code
    return response.status_code in _RETRYABLE_STATUS or response.status_code >= 500


# Anything the server would read as a credential in the query string. It
# refuses these with 401 even when the header is also present, so the SDK
# refuses to build such a URL at all rather than emitting a request that
# cannot succeed.
_CREDENTIAL_PARAMS = frozenset({"apikey", "api_key", "token", "access_token"})


def reject_credential_params(params: Mapping[str, Any]) -> None:
    offending = sorted(name for name in params if name.lower() in _CREDENTIAL_PARAMS)
    if offending:
        raise CredentialInQueryError(offending)


def _header(response: httpx.Response, name: str) -> str | None:
    value = response.headers.get(name)
    return value if value else None


def raise_if_error(response: httpx.Response, path: str, *, body: Any = None) -> None:
    if 300 <= response.status_code < 400:
        # Without this the redirect body reaches the decoder and surfaces as
        # "Input data was truncated", which says nothing about what happened.
        raise UnexpectedRedirectError(path, response.status_code, response.headers.get("location"))
    if response.status_code >= 400:
        raise error_for_status(
            response.status_code,
            path=path,
            body=safe_json(response) if body is None else body,
            request_id=_header(response, "x-request-id"),
            trace_id=_header(response, "x-trace-id"),
            retry_after=parse_retry_after(response),
            rate_limit=RateLimit.from_headers(response.headers),
        )


def _csv(value: Sequence[str] | str | None) -> str | None:
    values = as_sequence(value)
    return ",".join(values) if values else None


def list_query(
    *,
    sport: Sequence[str] | str | None = None,
    country: Sequence[str] | str | None = None,
    region: Sequence[str] | str | None = None,
    competition: Sequence[str] | str | None = None,
    meeting: Sequence[str] | str | None = None,
    event: Sequence[str] | str | None = None,
    venue: Sequence[str] | str | None = None,
    market: Sequence[str] | str | None = None,
    outcome: Sequence[str] | str | None = None,
    market_kind: Sequence[str] | str | None = None,
    main_only: bool | None = None,
    entrant: Sequence[str] | str | None = None,
    source: Sequence[str] | str | None = None,
    kind: Sequence[str] | str | None = None,
    pricing_group: Sequence[str] | str | None = None,
    pool: Sequence[str] | str | None = None,
    max_age: int | None = None,
    depth: str | None = None,
    rollup: float | None = None,
    competitor: Sequence[str] | str | None = None,
    start_from: datetime | str | None = None,
    start_to: datetime | str | None = None,
    after: str | None = None,
    before: str | None = None,
    limit: int | None = None,
    include: Sequence[str] | str | None = None,
    status: Sequence[str] | str | None = None,
) -> dict[str, Any]:
    # REST collections declare arrays with `explode: false`: multiple values
    # occupy one comma-separated parameter. SSE is deliberately different
    # (`explode: true`) and continues through `flatten()` unchanged.
    return {
        "sport": _csv(sport),
        "status": _csv(status),
        "country": _csv(country),
        "region": _csv(region),
        "competition": _csv(competition),
        "meeting": _csv(meeting),
        "event": _csv(event),
        "venue": _csv(venue),
        "market": _csv(market),
        "outcome": _csv(outcome),
        "marketKind": _csv(market_kind),
        "mainOnly": True if main_only else None,
        "entrant": _csv(entrant),
        "source": _csv(source),
        "kind": _csv(kind),
        "pricingGroup": _csv(pricing_group),
        "pool": _csv(pool),
        "maxAge": max_age,
        "depth": depth,
        "rollup": rollup,
        "competitor": _csv(competitor),
        "startFrom": format_time(start_from, name="start_from"),
        "startTo": format_time(start_to, name="start_to"),
        "after": after,
        "before": before,
        "limit": limit,
        "include": _csv(include),
    }
