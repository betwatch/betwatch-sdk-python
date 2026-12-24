from __future__ import annotations

from typing import Any, cast

import httpx
import pytest

from betwatch import Betwatch, InternalServerError, RacingScope, StreamContinuation
from betwatch._base_client import decode_model
from betwatch.types.snapshot import EventSnapshot


def _snapshot(*, source: list[str] | None = None, depth: str | None = None) -> EventSnapshot:
    stream: dict[str, Any] = {"cursor": "cur_1", "event": ["evt_1"], "source": source or []}
    if depth is not None:
        stream["depth"] = depth
    return decode_model(
        "/v2/events/evt_1/snapshot",
        __import__("json")
        .dumps(
            {
                "stream": stream,
                "event": {
                    "id": "evt_1",
                    "sport": "thoroughbred",
                    "name": "R1",
                    "scheduledStartAt": "2026-08-15T04:00:00Z",
                    "status": "open",
                    "racing": {"raceNumber": 1},
                },
                "entrants": [],
                "markets": [],
                "odds": [],
                "coverage": [],
            }
        )
        .encode(),
        EventSnapshot,
    )


def test_follow_uses_server_issued_continuation_scope() -> None:
    with Betwatch(api_key="bw_test", base_url="http://localhost:8888") as client:
        stream = client.follow(_snapshot(source=["sportsbet"]))
        full_stream = client.follow(_snapshot(source=["sportsbet"]), depth="full")
        preserved = client.follow(_snapshot(depth="full"))

    assert stream.cursor == "cur_1"
    assert stream._params["event"] == ("evt_1",)
    assert stream._params["source"] == ("sportsbet",)
    assert stream._params["snapshot"] == "none"
    assert stream._params["depth"] == "top"
    assert full_stream._params["depth"] == "full"
    assert preserved._params["depth"] == "full"


def test_snapshot_rejects_missing_or_empty_continuation_cursor() -> None:
    body = (
        b'{"stream":{"cursor":"","event":["evt_1"],"source":[]},'
        b'"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-15T04:00:00Z","status":"open"}}'
    )
    with pytest.raises(Exception, match="stream.cursor must be non-empty"):
        decode_model("/v2/events/evt_1/snapshot", body, EventSnapshot)


def test_racing_scope_owns_first_page_filters_and_page_cursor_is_token_only() -> None:
    class Raw:
        params: object | None = None

        def get(self, path: str, *, params: object) -> httpx.Response:
            self.params = params
            return httpx.Response(
                200,
                content=b'{"stream":{"cursor":"cur_1"},"events":[],"entrants":[],"markets":[],"odds":[],"coverage":[]}',
            )

        def close(self) -> None:
            return None

    raw = Raw()
    scope = RacingScope(
        sport=["thoroughbred", "greyhound"],
        country="au",
        market="win",
        entrant="ent_1",
    )
    client = Betwatch(api_key="bw_test", base_url="http://localhost:8888")
    object.__setattr__(client, "_raw", raw)
    try:
        client.snapshot(scope, limit=10, depth="top")
        assert raw.params == [
            ("sport", "thoroughbred,greyhound"),
            ("country", "au"),
            ("market", "win"),
            ("entrant", "ent_1"),
            ("depth", "top"),
            ("limit", "10"),
        ]
        client.snapshot_page(before="page_2")
        stream = client.stream(scope, snapshot="none")
    finally:
        client.close()

    assert raw.params == [
        ("before", "page_2"),
    ]
    assert stream._params["sport"] == ("thoroughbred", "greyhound")
    assert stream._params["country"] == ("au",)
    assert stream._params["market"] == ("win",)
    assert stream._params["depth"] == "top"


def test_stream_exposes_only_a_server_compatible_continuation() -> None:
    scope = RacingScope(event="evt_1", source="sportsbet")
    with Betwatch(api_key="bw_test", base_url="http://localhost:8888") as client:
        stream = client.stream(scope, snapshot="none")
        assert stream.continuation is None
        stream.cursor = "cur_latest"
        continuation = stream.continuation

    assert continuation is not None
    assert continuation.cursor == "cur_latest"
    assert continuation.event == ["evt_1"]
    assert continuation.source == ["sportsbet"]
    assert continuation.depth == "top"
    assert StreamContinuation.from_json(continuation.to_json()) == continuation
    # The same follow request the server names in a snapshot's `stream.url`.
    assert continuation.url == (
        "/v2/stream?cursor=cur_latest&depth=top&event=evt_1&snapshot=none&source=sportsbet"
    )


def test_a_continuation_without_url_still_follows() -> None:
    old = StreamContinuation.from_json(b'{"cursor":"cur_1","event":["evt_1"],"source":[]}')
    assert old.url is None
    with Betwatch(api_key="bw_test", base_url="http://localhost:8888") as client:
        assert client.follow(old).cursor == "cur_1"


def test_rest_retries_are_bounded_and_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = [
        httpx.Response(503, content=b'{"detail":"down"}'),
        httpx.Response(503, content=b'{"detail":"down"}'),
        httpx.Response(200, content=b'{"items":[]}'),
    ]

    class FakeRaw:
        def get(self, path: str, *, params: object) -> httpx.Response:
            return responses.pop(0)

        def close(self) -> None:
            return None

    client = Betwatch(api_key="bw_test", base_url="http://localhost:8888", max_retries=2)
    object.__setattr__(client, "_raw", FakeRaw())
    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    try:
        page = client.sources.list()
        assert not page.items
        assert not responses
    finally:
        client.close()


def test_rest_zero_retries_surfaces_first_status() -> None:
    class FakeRaw:
        def get(self, path: str, *, params: object) -> httpx.Response:
            return httpx.Response(503, content=b'{"code":"stream_unavailable"}')

        def close(self) -> None:
            return None

    client = Betwatch(api_key="bw_test", base_url="http://localhost:8888", max_retries=0)
    object.__setattr__(client, "_raw", FakeRaw())
    try:
        with pytest.raises(InternalServerError):
            client.sources.list()
    finally:
        client.close()


def test_rest_200_ok_does_not_double_decode_json(monkeypatch: pytest.MonkeyPatch) -> None:
    from betwatch import _base_client

    json_calls = 0
    orig_safe_json = _base_client.safe_json

    def counting_safe_json(resp: httpx.Response) -> Any:
        nonlocal json_calls
        json_calls += 1
        return orig_safe_json(resp)

    monkeypatch.setattr("betwatch._client.safe_json", counting_safe_json)
    monkeypatch.setattr("betwatch._base_client.safe_json", counting_safe_json)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'{"items":[]}')

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        max_retries=2,
        transport=httpx.MockTransport(handler),
    ) as client:
        page = client.sources.list()
    assert not page.items
    assert json_calls == 0


def test_rest_updates_rate_limit_on_retried_response(monkeypatch: pytest.MonkeyPatch) -> None:
    responses = [
        httpx.Response(
            503,
            content=b'{"code":"unavailable","detail":"busy"}',
            headers={"X-RateLimit-Limit": "120", "X-RateLimit-Remaining": "5"},
        ),
        httpx.Response(200, content=b'{"items":[]}'),
    ]
    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        max_retries=1,
        transport=httpx.MockTransport(lambda _: responses.pop(0)),
    ) as client:
        client.sources.list()
        assert client.rate_limit is not None
        assert client.rate_limit.remaining == 5


def test_rest_oversized_retry_after_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    from betwatch import RateLimitError

    calls = 0
    slept: list[float] = []
    monkeypatch.setattr("betwatch._client.time.sleep", slept.append)

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            429,
            content=b'{"code":"rate_limited","detail":"slow down"}',
            headers={"Retry-After": "120"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        max_retries=2,
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(RateLimitError) as caught:
            client.sources.list()
    assert calls == 1
    assert slept == []
    assert caught.value.retry_after == 120.0


def test_path_ids_are_percent_encoded_and_non_empty() -> None:
    seen_paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_paths.append(request.url.raw_path.decode())
        return httpx.Response(
            200,
            content=b'{"id":"evt_1","sport":"thoroughbred","name":"R1",'
            b'"scheduledStartAt":"2026-08-15T04:00:00Z","status":"open"}',
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        max_retries=0,
        transport=httpx.MockTransport(handler),
    ) as client:
        client.events.retrieve("evt_1/bad?api_key=leak#frag")
        with pytest.raises(ValueError, match="non-empty"):
            client.events.retrieve("   ")

    assert seen_paths == ["/v2/events/evt_1%2Fbad%3Fapi_key%3Dleak%23frag"]


def test_http_client_injection_blocks_redirects_and_preserves_ownership() -> None:
    from betwatch import UnexpectedRedirectError

    seen_hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_hosts.append(request.url.host)
        return httpx.Response(302, headers={"location": "https://evil.example/steal"})

    external = httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=True)
    with Betwatch(
        api_key="secret_token_9999",
        base_url="http://localhost:8888",
        max_retries=0,
        http_client=external,
    ) as client:
        assert "secret_token_9999" not in repr(client)
        with pytest.raises(UnexpectedRedirectError) as caught:
            client.sources.list()
        assert caught.value.location == "https://evil.example/steal"
    assert seen_hosts == ["localhost"]
    assert not external.is_closed
    external.close()

    with pytest.raises(ValueError, match="at most one"):
        Betwatch(
            api_key="test_key_0001",
            transport=httpx.MockTransport(handler),
            http_client=httpx.Client(),
        )


def test_rest_resources_accept_aware_datetime_and_float_timeout() -> None:
    from datetime import UTC, datetime

    seen_params: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_params.append(dict(request.url.params))
        return httpx.Response(200, content=b'{"items":[]}')

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        timeout=5.0,
        max_retries=0,
        transport=httpx.MockTransport(handler),
    ) as client:
        client.events.list(
            start_from=datetime(2026, 12, 15, 4, 0, tzinfo=UTC),
            start_to=datetime(2026, 12, 15, 8, 0, tzinfo=UTC),
        )
        with pytest.raises(ValueError, match="timezone-aware"):
            client.events.list(start_from=datetime(2026, 12, 15, 4, 0))

    assert seen_params == [{"startFrom": "2026-12-15T04:00:00Z", "startTo": "2026-12-15T08:00:00Z"}]


async def test_async_iter_returns_direct_async_iterator() -> None:
    import inspect

    from betwatch import AsyncBetwatch

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b'{"items":[]}')

    async with AsyncBetwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        timeout=5.0,
        transport=httpx.MockTransport(handler),
    ) as client:
        assert not inspect.iscoroutinefunction(client.events.iter)
        assert not inspect.isasyncgenfunction(client.events.iter)
        rows = [row async for row in client.events.iter()]
        assert rows == []


def test_rest_advertises_zstd_gzip_and_maps_compression_required_406() -> None:
    from betwatch import CompressionRequiredError

    seen_ae: list[str | None] = []
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_ae.append(request.headers.get("accept-encoding"))
        if calls == 1:
            return httpx.Response(200, content=b'{"items":[]}')
        return httpx.Response(
            406,
            content=b'{"code":"compression_required","detail":"Send Accept-Encoding"}',
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        max_retries=2,
        transport=httpx.MockTransport(handler),
    ) as client:
        client.sources.list()
        with pytest.raises(CompressionRequiredError) as caught:
            client.sources.list()

    assert seen_ae == ["zstd, gzip", "zstd, gzip"]
    assert caught.value.status_code == 406
    assert caught.value.code == "compression_required"
    assert calls == 2  # 406 compression_required is terminal and not retried


@pytest.mark.parametrize("value", [-1, True, 1.5])
def test_max_retries_rejects_invalid_values(value: object) -> None:
    with pytest.raises(ValueError, match="max_retries"):
        Betwatch(api_key="bw_test", max_retries=cast(Any, value))
