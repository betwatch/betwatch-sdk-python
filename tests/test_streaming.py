from __future__ import annotations

import pytest

from betwatch import OddsFrame, ResyncRequired, StreamDecodeError
from betwatch._base_client import stream_headers_and_query
from betwatch._streaming import SSEDecoder, frame_from_sse, iter_sse


def test_decoder_parses_named_event_and_keeps_last_event_id() -> None:
    raw = (
        b"id: cur_1\n"
        b"event: ready\n"
        b'data: {"cursor":"cur_1"}\n'
        b"\n"
        b": keepalive\n"
        b"\n"
        b"id: cur_2\n"
        b"event: odds\n"
        b'data: {"eventId":"evt_1","market":"win","entrantId":"ent_1",'
        b'"sourceId":"sportsbet","kind":"fixed",'
        b'"status":"open","price":3.2}\n'
        b"\n"
    )
    events = list(SSEDecoder().iter_bytes(iter([raw[:17], raw[17:40], raw[40:]])))
    named = [event for event in events if event.event]
    assert [event.event for event in named] == ["ready", "odds"]
    assert named[0].id == "cur_1"
    assert named[1].id == "cur_2"
    frame = frame_from_sse(named[1])
    assert isinstance(frame, OddsFrame)
    assert frame.data.price == 3.2
    assert frame.cursor == "cur_2"


def test_odds_set_frame_decodes_live_shaped_rows() -> None:
    raw = (
        b"id: cur_set\n"
        b"event: odds_set\n"
        b'data: {"eventId":"evt_1","market":"win","items":['
        b'{"eventId":"evt_1","market":"win","entrantId":"ent_1",'
        b'"sourceId":"ladbrokes","kind":"fixed",'
        b'"status":"open","price":4.2}]}\n'
        b"\n"
    )
    events = list(SSEDecoder().iter_bytes(iter([raw])))
    frame = frame_from_sse(events[0])
    from betwatch import OddsSetFrame
    from betwatch.types.stream import iter_odds

    assert isinstance(frame, OddsSetFrame)
    rows = list(iter_odds(frame))
    assert len(rows) == 1
    assert rows[0].source_id == "ladbrokes"
    assert rows[0].price == 4.2
    assert frame.cursor == "cur_set"


def test_iter_sse_skips_comments_and_frame_policy_skips_ping() -> None:
    raw = (
        b"id: cur_ping\n"
        b"event: ping\n"
        b'data: {"cursor":"cur_ping"}\n'
        b"\n"
        b"id: cur_event\n"
        b"event: event\n"
        b'data: {"id":"evt_1","status":"open","scheduledStartAt":"2026-08-14T04:00:00Z"}\n'
        b"\n"
    )
    decoded = list(iter_sse(iter([raw])))
    assert decoded[0].event == "ping"
    assert decoded[0].id == "cur_ping"
    frames = [frame_from_sse(sse) for sse in decoded]
    assert frames[0] is None
    assert frames[1] is not None
    assert frames[1].type == "event"
    assert frames[1].cursor == "cur_event"


def test_ping_payload_cursor_must_match_sse_id() -> None:
    raw = b'id: cur_1\nevent: ping\ndata: {"cursor":"cur_2"}\n\n'
    event = list(SSEDecoder().iter_bytes(iter([raw])))[0]
    with pytest.raises(StreamDecodeError, match="does not match"):
        frame_from_sse(event)


def test_error_frame_incomplete_snapshot_is_resync() -> None:
    raw = b'id: cur_err\nevent: error\ndata: {"code":"incomplete_snapshot","detail":"hydrate failed","traceId":"abc"}\n\n'
    events = list(SSEDecoder().iter_bytes(iter([raw])))
    with pytest.raises(ResyncRequired) as raised:
        frame_from_sse(events[0])
    assert raised.value.reason == "incomplete_snapshot"


def test_error_frame_other_codes_are_status_errors() -> None:
    from betwatch import APIStatusError

    raw = b'id: cur_err\nevent: error\ndata: {"code":"stream_unavailable","detail":"nats down","traceId":"abc"}\n\n'
    events = list(SSEDecoder().iter_bytes(iter([raw])))
    with pytest.raises(APIStatusError) as raised:
        frame_from_sse(events[0])
    assert raised.value.code == "stream_unavailable"
    assert raised.value.trace_id == "abc"


def test_frame_from_sse_raises_resync_and_stops_retry() -> None:
    raw = b'id: cur_rs\nevent: resync\ndata: {"reason":"entity_merged","resyncToken":"rst_1"}\n\n'
    events = list(SSEDecoder().iter_bytes(iter([raw])))
    with pytest.raises(ResyncRequired) as raised:
        frame_from_sse(events[0])
    assert raised.value.cursor == "cur_rs"
    assert raised.value.reason == "entity_merged"
    assert raised.value.resync_token == "rst_1"

    # Unknown future resync reasons still decode cleanly as "unknown".
    future = b'id: cur_f\nevent: resync\ndata: {"reason":"shard_rebalanced"}\n\n'
    with pytest.raises(ResyncRequired) as raised_future:
        frame_from_sse(list(SSEDecoder().iter_bytes(iter([future])))[0])
    assert raised_future.value.reason == "unknown"


def test_watch_spends_the_resync_token_on_its_re_snapshot() -> None:
    """The token waives the re-snapshot's charge only if it reaches that request."""
    import httpx

    from betwatch import Betwatch, SyncFrame

    snapshot_params: list[dict[str, str]] = []
    streams = iter(
        [
            b'id: cur_rs\nevent: resync\ndata: {"reason":"entity_merged","resyncToken":"rst_1"}\n\n',
            b'id: cur_2\nevent: sync\ndata: {"cursor":"cur_2"}\n\n',
        ]
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/events/evt_1/snapshot":
            snapshot_params.append(dict(request.url.params))
            return httpx.Response(
                200,
                content=b'{"stream":{"cursor":"cur_1","event":["evt_1"]},'
                b'"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
                b'"scheduledStartAt":"2026-08-15T04:00:00Z","status":"open"}}',
            )
        return httpx.Response(
            200, content=next(streams), headers={"content-type": "text/event-stream"}
        )

    client = Betwatch(api_key="[REDACTED:api-key]", base_url="http://localhost:8888", max_retries=0)
    object.__setattr__(
        client,
        "_raw",
        httpx.Client(base_url="http://localhost:8888", transport=httpx.MockTransport(handler)),
    )
    with client, client.watch("evt_1") as live:
        frame = next(iter(live))

    assert isinstance(frame, SyncFrame)
    assert snapshot_params == [{"depth": "top"}, {"depth": "top", "resyncToken": "rst_1"}]


def test_malformed_known_frame_is_not_downgraded_to_unknown() -> None:
    raw = b'id: cur_bad\nevent: odds\ndata: {"eventId":"evt_1"}\n\n'
    event = list(SSEDecoder().iter_bytes(iter([raw])))[0]
    with pytest.raises(StreamDecodeError) as raised:
        frame_from_sse(event)
    assert raised.value.event == "odds"
    assert raised.value.cursor == "cur_bad"


def test_resume_replays_a_withdrawal_that_failed_to_decode(monkeypatch) -> None:
    import json

    import httpx

    from betwatch import Betwatch

    quote = {
        "eventId": "evt_1",
        "entrantId": "ent_1",
        "market": "win",
        "sourceId": "sportsbet",
        "kind": "fixed",
        "status": "open",
        "price": 3.4,
    }
    snapshot = json.loads(_snapshot_bytes("cur_rest"))
    snapshot["odds"] = [quote]
    withdrawn = {**quote, "status": "withdrawn", "price": None}
    clear = b"event: odds\nid: cur_clear\ndata: " + json.dumps(withdrawn).encode() + b"\n\n"
    streams = {
        "cur_rest": b'event: sync\nid: cur_sync\ndata: {"cursor":"cur_sync"}\n\n'
        b'event: ping\nid: cur_ping\ndata: {"cursor":"cur_ping"}\n\n'
        + clear.replace(b'"eventId"', b'"missing"'),
        "cur_ping": clear + clear.replace(b"cur_clear", b"cur_repeat"),
    }

    def send(request: httpx.Request, **kwargs) -> httpx.Response:
        if request.url.path == "/v2/events/evt_1/snapshot":
            return httpx.Response(200, json=snapshot, request=request)
        assert request.url.path == "/v2/stream"
        assert request.url.params["snapshot"] == "none"
        assert request.url.params["event"] == "evt_1"
        assert request.url.params["source"] == "sportsbet"
        return httpx.Response(
            200, content=streams[request.headers["Last-Event-ID"]], request=request
        )

    with Betwatch(api_key="offline") as client:
        monkeypatch.setattr(client._raw, "send", send)
        card = client.events.snapshot("evt_1", source="sportsbet")
        with client.follow(card, reconnect=False) as live:
            with pytest.raises(StreamDecodeError) as exc:
                for frame in live:
                    assert frame.type == "sync"
            assert exc.value.cursor == "cur_clear"
            assert card.price("ent_1", "sportsbet") == 3.4
            checkpoint = live.continuation
        assert checkpoint is not None
        assert checkpoint.cursor == "cur_ping"
        with client.follow(checkpoint, reconnect=False) as resumed:
            assert [card.apply(frame) for frame in resumed] == [True, False]
            assert resumed.cursor == "cur_repeat"
        assert card.price("ent_1", "sportsbet") is None


async def test_async_failed_frame_keeps_the_snapshot_position(monkeypatch) -> None:
    import httpx

    from betwatch import AsyncBetwatch, StreamContinuation

    async def send(request: httpx.Request, **kwargs) -> httpx.Response:
        return httpx.Response(
            200, content=b"event: odds\nid: cur_bad\ndata: {}\n\n", request=request
        )

    async with AsyncBetwatch(api_key="offline") as client:
        monkeypatch.setattr(client._raw, "send", send)
        start = StreamContinuation(cursor="cur_rest", event=["evt_1"])
        async with client.follow(start, reconnect=False) as live:
            with pytest.raises(StreamDecodeError):
                await anext(aiter(live))
            assert live.cursor == "cur_rest"


def test_valid_future_frame_remains_forward_compatible() -> None:
    from betwatch import UnknownFrame

    raw = b'id: cur_future\nevent: dividend\ndata: {"amount":1.23}\n\n'
    event = list(SSEDecoder().iter_bytes(iter([raw])))[0]
    frame = frame_from_sse(event)
    assert isinstance(frame, UnknownFrame)
    assert frame.name == "dividend"


def test_empty_event_id_fails_closed_instead_of_reusing_stale_cursor() -> None:
    raw = b'id:\nevent: ping\ndata: {"cursor":""}\n\n'
    event = list(SSEDecoder().iter_bytes(iter([raw])))[0]
    assert event.id == ""
    with pytest.raises(StreamDecodeError):
        frame_from_sse(event)


def test_decoder_handles_crlf_and_multiline_data() -> None:
    raw = b'id: cur_coverage\r\nevent: coverage\r\ndata: {"eventId":"evt_1","market":"win",\r\ndata: "sourceId":"sportsbet","status":"open"}\r\n\r\n'
    events = list(SSEDecoder().iter_bytes(iter([raw])))
    assert len(events) == 1
    frame = frame_from_sse(events[0])
    assert frame is not None
    assert frame.type == "coverage"


def test_initial_cursor_becomes_last_event_id_and_snapshot_none() -> None:
    headers, query = stream_headers_and_query(
        {"snapshot": "full", "cursor": "old", "event": ["evt_1"]},
        "cur_from_snapshot",
    )
    assert headers["Last-Event-ID"] == "cur_from_snapshot"
    assert query["snapshot"] == "none"
    assert "cursor" not in query
    assert query["event"] == ["evt_1"]


def test_fresh_stream_keeps_snapshot_full_without_cursor() -> None:
    headers, query = stream_headers_and_query({"snapshot": "full", "event": ["evt_1"]}, None)
    assert "Last-Event-ID" not in headers
    assert query["snapshot"] == "full"


def test_stream_enter_retries_connect_error_when_reconnect() -> None:
    import httpx

    from betwatch import Betwatch
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "none"}, reconnect=True)
    calls = {"n": 0}

    class FakeResponse:
        def iter_bytes(self):
            return iter(())

        def close(self) -> None:
            return None

    def fake_open() -> FakeResponse:
        calls["n"] += 1
        if calls["n"] < 3:
            raise httpx.ConnectError("refused")
        return FakeResponse()

    object.__setattr__(stream, "_open", fake_open)
    slept: list[float] = []

    def fake_sleep(seconds: float) -> None:
        slept.append(seconds)

    import betwatch._client as client_mod

    original = client_mod.time.sleep
    object.__setattr__(client_mod.time, "sleep", fake_sleep)
    try:
        with stream:
            assert calls["n"] == 3
        assert slept and all(0 <= item <= 8 for item in slept)
    finally:
        object.__setattr__(client_mod.time, "sleep", original)
        client.close()


@pytest.mark.parametrize(
    ("body", "resync"),
    [
        (
            b'{"code":"cursor_scope_changed","detail":"cursor does not match this stream scope"}',
            True,
        ),
        # A Cloudflare edge error: also a 409, but not a Betwatch problem.
        (b'{"title":"Error 1001","status":409,"detail":"Cloudflare is unable to resolve"}', False),
    ],
)
def test_stream_open_409_is_resync_required_only_with_a_betwatch_code(
    body: bytes, resync: bool
) -> None:
    from betwatch import APIStatusError, Betwatch, CursorError, ResyncRequired
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "none"}, reconnect=True)

    class FakeResponse:
        status_code = 409
        headers = {"x-trace-id": "trace-409"}

        def read(self) -> bytes:
            return body

        def close(self) -> None:
            return None

    class FakeRaw:
        def build_request(self, *args: object, **kwargs: object) -> object:
            return object()

        def send(self, request: object, stream: bool = False) -> FakeResponse:
            return FakeResponse()

        def close(self) -> None:
            return None

    object.__setattr__(client, "_raw", FakeRaw())
    try:
        if resync:
            with pytest.raises(ResyncRequired) as raised:
                stream._open()
            assert raised.value.reason == "cursor_scope_changed"
        else:
            with pytest.raises(APIStatusError) as edge:
                stream._open()
            assert not isinstance(edge.value, (CursorError, ResyncRequired))
            assert edge.value.status_code == 409
    finally:
        client.close()


def test_stream_enter_does_not_retry_auth_errors() -> None:
    from betwatch import AuthenticationError, Betwatch
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "none"}, reconnect=True)
    calls = {"n": 0}

    def fake_open() -> object:
        calls["n"] += 1
        raise AuthenticationError("nope", status_code=401, path="/v2/stream")

    object.__setattr__(stream, "_open", fake_open)
    try:
        with pytest.raises(AuthenticationError):
            with stream:
                pass
        assert calls["n"] == 1
    finally:
        client.close()


def test_stream_enter_retries_bounded_by_max_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    import httpx

    from betwatch import Betwatch, InternalServerError, PermissionDeniedError
    from betwatch._client import Stream

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)

    # max_retries=0 fails immediately on initial 503.
    client0 = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9", max_retries=0)
    stream0 = Stream(client0, {"snapshot": "none"}, reconnect=True)
    calls0 = {"n": 0}

    def fake_open_503() -> object:
        calls0["n"] += 1
        raise InternalServerError("down", status_code=503, path="/v2/stream")

    object.__setattr__(stream0, "_open", fake_open_503)
    try:
        with pytest.raises(InternalServerError):
            with stream0:
                pass
        assert calls0["n"] == 1
    finally:
        client0.close()

    # max_retries=2 retries initial 503 up to 2 times (3 attempts total), then raises.
    client2 = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9", max_retries=2)
    stream2 = Stream(client2, {"snapshot": "none"}, reconnect=True)
    calls2 = {"n": 0}

    def fake_open_503_twice() -> object:
        calls2["n"] += 1
        raise InternalServerError("down", status_code=503, path="/v2/stream")

    object.__setattr__(stream2, "_open", fake_open_503_twice)
    try:
        with pytest.raises(InternalServerError):
            with stream2:
                pass
        assert calls2["n"] == 3
    finally:
        client2.close()

    # Non-retryable 403 never retries on initial connect even with max_retries=2.
    client_nr = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9", max_retries=2)
    stream_nr = Stream(client_nr, {"snapshot": "none"}, reconnect=True)
    calls_nr = {"n": 0}

    def fake_open_403() -> object:
        calls_nr["n"] += 1
        raise PermissionDeniedError("denied", status_code=403, path="/v2/stream")

    object.__setattr__(stream_nr, "_open", fake_open_403)
    try:
        with pytest.raises(PermissionDeniedError):
            with stream_nr:
                pass
        assert calls_nr["n"] == 1
    finally:
        client_nr.close()

    # Initial TransportError is also capped by max_retries instead of looping forever.
    from betwatch import APIConnectionError

    client_net = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9", max_retries=2)
    stream_net = Stream(client_net, {"snapshot": "none"}, reconnect=True)
    calls_net = {"n": 0}

    def fake_open_net() -> object:
        calls_net["n"] += 1
        raise httpx.ConnectError("refused")

    object.__setattr__(stream_net, "_open", fake_open_net)
    try:
        with pytest.raises(APIConnectionError):
            with stream_net:
                pass
        assert calls_net["n"] == 3
    finally:
        client_net.close()


def test_stream_presync_clean_eof_without_provisional_restarts_then_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from betwatch import Betwatch, BootstrapFailedError, RacingScope
    from betwatch._client import MAX_BOOTSTRAP_RESTARTS

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    opens = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal opens
        opens += 1
        # Clean EOF after ready (no provisional data frames yielded).
        return httpx.Response(
            200,
            content=b'id: cur_r\nevent: ready\ndata: {"cursor":"cur_r"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(BootstrapFailedError):
            with client.stream(RacingScope(event="evt_1"), snapshot="full", reconnect=True) as live:
                list(live)
    assert opens == MAX_BOOTSTRAP_RESTARTS + 1


def test_stream_clean_close_before_sync_is_resync() -> None:
    from betwatch import Betwatch, ResyncRequired
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "full"}, reconnect=True)

    class FakeResponse:
        def iter_bytes(self):
            return iter(
                (
                    b'id: cur_ready\nevent: ready\ndata: {"cursor":"cur_ready"}\n\n',
                    b'id: cur_ready\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
                )
            )

        def close(self) -> None:
            return None

    object.__setattr__(stream, "_response", FakeResponse())
    try:
        with pytest.raises(ResyncRequired) as raised:
            list(stream)
        assert raised.value.reason == "incomplete_snapshot"
    finally:
        client.close()


def test_stream_keyboard_interrupt_closes_and_raises() -> None:
    from betwatch import Betwatch
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "none"}, reconnect=False)
    closed = {"n": 0}

    class FakeResponse:
        def iter_bytes(self) -> object:
            raise KeyboardInterrupt

        def close(self) -> None:
            closed["n"] += 1

    object.__setattr__(stream, "_response", FakeResponse())
    with pytest.raises(KeyboardInterrupt):
        list(stream)
    assert closed["n"] >= 1
    client.close()


def test_resume_reconnects_with_the_last_frame_id_not_the_original_cursor() -> None:
    """A drop mid-stream resumes at the last frame applied, not where we started."""
    import httpx

    from betwatch import Betwatch, OddsFrame
    from betwatch._client import Stream

    client = Betwatch(api_key="bw_test", base_url="http://127.0.0.1:9")
    stream = Stream(client, {"snapshot": "none", "cursor": "cur_start"}, reconnect=True)

    row = (
        b'{"eventId":"evt_1","market":"win","entrantId":"ent_1",'
        b'"sourceId":"sportsbet","kind":"fixed",'
        b'"status":"open","price":3.4}'
    )
    first = b'event: sync\nid: cur_sync\ndata: {"cursor":"cur_sync"}\n\n'
    first += b"event: odds\nid: cur_last\ndata: " + row + b"\n\n"

    opens: list[str | None] = []

    class FakeResponse:
        def __init__(self, chunks: bytes) -> None:
            self._chunks = chunks

        def iter_bytes(self):
            yield self._chunks
            raise httpx.ReadError("dropped")

        def close(self) -> None:
            return None

    def fake_open() -> FakeResponse:
        opens.append(stream.cursor)
        if len(opens) == 1:
            return FakeResponse(first)
        raise KeyboardInterrupt  # stop the test once we have seen the resume cursor

    object.__setattr__(stream, "_open", fake_open)
    try:
        with pytest.raises(KeyboardInterrupt):
            for frame in stream:
                assert isinstance(frame, (OddsFrame, type(frame)))
    finally:
        client.close()

    assert opens[0] == "cur_start", "first connect uses the bootstrap cursor"
    assert opens[1] == "cur_last", "the resume uses the last frame id, not cur_start"


def _snapshot_bytes(cursor: str) -> bytes:
    return (
        b'{"stream":{"cursor":"' + cursor.encode() + b'","event":["evt_1"],'
        b'"source":["sportsbet"]},"event":{"id":"evt_1","sport":"thoroughbred",'
        b'"name":"R1","scheduledStartAt":"2026-08-15T04:00:00Z","status":"open"},'
        b'"entrants":[],"markets":[],"odds":[],"coverage":[]}'
    )


def test_409_cursor_expired_recovers_by_re_bootstrapping_over_rest() -> None:
    """The documented recovery, end to end.

    A dead cursor raises ResyncRequired rather than reconnecting with it; the
    caller re-snapshots over REST and follows the fresh cursor, which is what
    goes out as Last-Event-ID.
    """
    import httpx

    from betwatch import Betwatch, CursorError, ResyncRequired
    from betwatch._base_client import decode_model
    from betwatch.types.snapshot import EventSnapshot

    stale = decode_model("/v2/events/evt_1/snapshot", _snapshot_bytes("cur_stale"), EventSnapshot)
    fresh = decode_model("/v2/events/evt_1/snapshot", _snapshot_bytes("cur_fresh"), EventSnapshot)

    sent: list[dict[str, str]] = []

    class Raw:
        def __init__(self) -> None:
            self.opens = 0

        def build_request(self, method, url, *, params, headers, timeout):
            return httpx.Request(
                method, "http://localhost:8888" + url, params=params, headers=headers
            )

        def send(self, request, *, stream):
            self.opens += 1
            sent.append(dict(request.headers))
            if self.opens == 1:
                return httpx.Response(
                    409,
                    request=request,
                    json={
                        "type": "x",
                        "title": "Conflict",
                        "status": 409,
                        "detail": "cursor is older than your replay window",
                        "code": "cursor_expired",
                        "requestId": "01K3F9QW2H",
                    },
                )
            return httpx.Response(200, request=request, content=b"")

        def close(self) -> None:
            return None

    raw = Raw()
    client = Betwatch(api_key="bw_test", base_url="http://localhost:8888")
    object.__setattr__(client, "_raw", raw)
    try:
        with pytest.raises(ResyncRequired) as caught:
            with client.follow(stale, reconnect=False):
                pass

        assert caught.value.reason == "cursor_expired"
        assert caught.value.cursor == "cur_stale"
        cause = caught.value.__cause__
        assert isinstance(cause, CursorError), type(cause)
        assert cause.status_code == 409
        assert cause.request_id == "01K3F9QW2H"

        # the documented recovery: bootstrap again, follow the cursor it returned
        with client.follow(fresh, reconnect=False):
            pass
    finally:
        client.close()

    assert raw.opens == 2
    assert sent[0]["last-event-id"] == "cur_stale"
    assert sent[1]["last-event-id"] == "cur_fresh", "must reconnect with the fresh cursor"
    assert all("bw_test" not in str(h.get("last-event-id", "")) for h in sent)


def test_a_dead_cursor_is_never_retried_with_itself() -> None:
    """Reconnecting with an expired cursor is an infinite loop, so it must not happen."""
    import httpx

    from betwatch import Betwatch, ResyncRequired, StreamContinuation

    class Raw:
        def __init__(self) -> None:
            self.opens = 0

        def build_request(self, method, url, *, params, headers, timeout):
            return httpx.Request(
                method, "http://localhost:8888" + url, params=params, headers=headers
            )

        def send(self, request, *, stream):
            self.opens += 1
            return httpx.Response(
                409,
                request=request,
                json={
                    "type": "x",
                    "title": "Conflict",
                    "status": 409,
                    "detail": "cursor was minted for a different filter set",
                    "code": "cursor_scope_changed",
                    "requestId": "01K3F9QW2H",
                },
            )

        def close(self) -> None:
            return None

    raw = Raw()
    client = Betwatch(api_key="bw_test", base_url="http://localhost:8888")
    object.__setattr__(client, "_raw", raw)
    stream = client.follow(
        StreamContinuation(cursor="cur_wrong_scope", event=["evt_1"]), reconnect=True
    )
    try:
        with pytest.raises(ResyncRequired):
            with stream:
                pass
    finally:
        client.close()

    assert raw.opens == 1, "reconnect=True must not retry a cursor the server rejected"


def test_full_snapshot_frames_before_sync_have_no_cursor() -> None:
    """A `snapshot=full` bootstrap sends its state id-less; `sync` brings the first id."""
    raw = (
        b'event: event\ndata: {"id":"evt_1","status":"open"}\n\n'
        b"event: entrant\n"
        b'data: {"id":"ent_1","eventId":"evt_1","competitorId":"cmp_1","name":"A"}\n\n'
        b'id: cur_s\nevent: sync\ndata: {"cursor":"cur_s"}\n\n'
        b'id: cur_2\nevent: event\ndata: {"id":"evt_1","status":"closed"}\n\n'
    )
    frames = [frame_from_sse(sse) for sse in iter_sse(iter([raw]))]
    assert [(f.type, f.cursor) for f in frames if f] == [
        ("event", None),
        ("entrant", None),
        ("sync", "cur_s"),
        ("event", "cur_2"),
    ]


def test_control_frames_still_require_an_id() -> None:
    raw = b'event: sync\ndata: {"cursor":"cur_s"}\n\n'
    with pytest.raises(StreamDecodeError):
        frame_from_sse(next(iter_sse(iter([raw]))))


@pytest.mark.parametrize("eol", [b"\n", b"\r\n", b"\r"])
def test_decoder_is_independent_of_chunk_boundaries(eol: bytes) -> None:
    raw = (
        b': hi\n\nid: cur_1\nevent: ping\ndata: {"cursor":"cur_1"}\n\n'
        b"id: cur_2\nevent: dividend\ndata: [1,\ndata: 2]\n\n"
    ).replace(b"\n", eol)
    whole = [(e.event, e.id, e.data) for e in iter_sse(iter([raw]))]
    assert whole == [("ping", "cur_1", '{"cursor":"cur_1"}'), ("dividend", "cur_2", "[1,\n2]")]
    for size in (1, 2, 3, 5):
        chunks = [raw[i : i + size] for i in range(0, len(raw), size)]
        assert [(e.event, e.id, e.data) for e in iter_sse(iter(chunks))] == whole


def test_sse_decoder_comment_keepalive_after_id_emits_no_empty_event() -> None:
    raw = b'id: cur_1\nevent: ping\ndata: {"cursor":"cur_1"}\n\n: keepalive\n\n\n'
    events = list(iter_sse(iter([raw])))
    assert [(e.event, e.id) for e in events] == [("ping", "cur_1")]


def test_stream_backoff_and_transport_retry_delay_never_overflow() -> None:
    from betwatch._base_client import transport_retry_delay
    from betwatch._client import _stream_backoff

    for attempt in (0, 5, 100, 1024, 10_000):
        b = _stream_backoff(attempt)
        assert 0.0 <= b <= 8.0
        d = transport_retry_delay(attempt)
        assert 0.0 <= d <= 8.0


def test_stream_open_rejects_3xx_204_and_non_sse_content_type() -> None:
    import httpx

    from betwatch import APIDecodeError, Betwatch, RacingScope, UnexpectedRedirectError

    responses = [
        httpx.Response(302, headers={"location": "https://other.example/v2/stream"}),
        httpx.Response(204, content=b""),
        httpx.Response(200, content=b"<html>oops</html>", headers={"content-type": "text/html"}),
    ]
    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(lambda _: responses.pop(0)),
    ) as client:
        with pytest.raises(UnexpectedRedirectError) as redir:
            with client.stream(RacingScope(event="evt_1"), reconnect=False):
                pass
        assert redir.value.location == "https://other.example/v2/stream"

        with pytest.raises(APIDecodeError):
            with client.stream(RacingScope(event="evt_1"), reconnect=False):
                pass

        with pytest.raises(StreamDecodeError, match="Content-Type"):
            with client.stream(RacingScope(event="evt_1"), reconnect=False):
                pass


def test_stream_eof_and_transport_error_backoff_without_ready_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from betwatch import Betwatch, EventFrame, RacingScope

    slept: list[float] = []
    monkeypatch.setattr("betwatch._client.time.sleep", slept.append)
    monkeypatch.setattr("betwatch._client._stream_backoff", lambda attempt: float(attempt + 1))

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls <= 2:
            return httpx.Response(
                200,
                content=b'id: cur_0\nevent: ready\ndata: {"cursor":"cur_0"}\n\n',
                headers={"content-type": "text/event-stream"},
            )
        if calls == 3:
            # Cursor advances via ping -> resets backoff attempt counter to 0.
            return httpx.Response(
                200,
                content=(
                    b'id: cur_0\nevent: ready\ndata: {"cursor":"cur_0"}\n\n'
                    b'id: cur_1\nevent: ping\ndata: {"cursor":"cur_1"}\n\n'
                ),
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(
            200,
            content=b'id: cur_2\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        with client.stream(RacingScope(event="evt_1"), snapshot="none", reconnect=True) as stream:
            got = []
            for frame in stream:
                got.append(frame)
                if isinstance(frame, EventFrame) and frame.cursor == "cur_2":
                    break

    # ReadyFrame alone did NOT reset attempt (1.0 then 2.0); advancing to cur_1 DID reset it to 1.0.
    assert slept == [1.0, 2.0, 1.0]


def test_stream_reconnect_retries_503_and_committed_error_frame(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from betwatch import Betwatch, EventFrame, RacingScope

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    seen_last_event_ids: list[str | None] = []
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_last_event_ids.append(request.headers.get("last-event-id"))
        if calls == 1:
            return httpx.Response(
                200,
                content=(
                    b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n'
                    b'id: cur_2\nevent: error\ndata: {"code":"stream_unavailable","detail":"restarting"}\n\n'
                ),
                headers={"content-type": "text/event-stream"},
            )
        if calls == 2:
            return httpx.Response(
                503,
                content=b'{"code":"stream_unavailable","detail":"warming up"}',
            )
        return httpx.Response(
            200,
            content=b'id: cur_3\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        with client.stream(RacingScope(event="evt_1"), snapshot="none", reconnect=True) as stream:
            for frame in stream:
                if isinstance(frame, EventFrame) and frame.cursor == "cur_3":
                    break

    assert seen_last_event_ids == [None, "cur_2", "cur_2"]


def test_stream_provisional_full_snapshot_drop_raises_resync_not_mixed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from betwatch import Betwatch, EventFrame, RacingScope, ResyncRequired

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)

    class MidBootstrapDrop(httpx.SyncByteStream):
        def __iter__(self):
            yield (
                b'event: event\ndata: {"id":"evt_1","status":"open",'
                b'"scheduledStartAt":"2026-08-14T04:00:00Z"}\n\n'
            )
            raise httpx.ReadError("connection reset mid snapshot")

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200,
                stream=MidBootstrapDrop(),
                headers={"content-type": "text/event-stream"},
            )
        ),
    ) as client:
        with client.stream(RacingScope(event="evt_1"), snapshot="full", reconnect=True) as stream:
            it = iter(stream)
            first = next(it)
            assert isinstance(first, EventFrame)
            with pytest.raises(ResyncRequired) as caught:
                next(it)
            assert caught.value.reason == "incomplete_snapshot"


def test_stream_frames_filter_validation_continuation_and_narrowing() -> None:
    from typing import Any, cast

    import httpx

    from betwatch import Betwatch, RacingScope, StreamContinuation

    seen_frames: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_frames.append(request.url.params.get_list("frames"))
        return httpx.Response(
            200,
            content=b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        with pytest.raises(ValueError, match="must not be empty"):
            client.stream(RacingScope(event="evt_1"), frames=())
        with pytest.raises(ValueError, match="invalid frames value"):
            client.stream(RacingScope(event="evt_1"), frames=cast(Any, ("odds_set",)))

        with client.stream(
            RacingScope(event="evt_1"),
            snapshot="none",
            frames=("event", "entrant"),
            reconnect=False,
        ) as s:
            list(s)
            assert s.continuation is not None
            cont = StreamContinuation.from_json(s.continuation.to_json())
            assert cont.frames == ["event", "entrant"]

        # Narrowing on follow() is permitted; widening is rejected.
        with client.follow(cont, frames=("event",), reconnect=False) as s2:
            list(s2)
        with pytest.raises(ValueError, match="cannot widen"):
            client.follow(cont, frames=("event", "odds"), reconnect=False)

    assert seen_frames == [["event", "entrant"], ["event"]]


def test_stream_gzip_negotiation_incremental_flush_and_decoding_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import zlib

    import httpx

    from betwatch import Betwatch, BetwatchError, EventFrame, RacingScope

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    seen_headers: list[tuple[str | None, str | None]] = []

    class FlushedGzipStream(httpx.SyncByteStream):
        def __iter__(self):
            comp = zlib.compressobj(wbits=16 + zlib.MAX_WBITS)
            for payload in (
                b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n',
                b'id: cur_2\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
            ):
                yield comp.compress(payload) + comp.flush(zlib.Z_SYNC_FLUSH)
            yield comp.flush()

    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        seen_headers.append(
            (request.url.params.get("compress"), request.headers.get("accept-encoding"))
        )
        if calls == 1:
            return httpx.Response(
                200,
                stream=FlushedGzipStream(),
                headers={
                    "content-type": "text/event-stream",
                    "content-encoding": "gzip",
                },
            )
        if calls == 2:
            # Server may fall back to identity when compressed cap is reached.
            return httpx.Response(
                200,
                content=b'id: cur_3\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
                headers={"content-type": "text/event-stream"},
            )
        # Unexpected encoding triggers StreamDecodeError.
        return httpx.Response(
            200,
            content=b"...",
            headers={"content-type": "text/event-stream", "content-encoding": "br"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        stream_compression="gzip",
        transport=httpx.MockTransport(handler),
    ) as client:
        with client.stream(RacingScope(event="evt_1"), reconnect=False) as s1:
            frames1 = list(s1)
        assert isinstance(frames1[-1], EventFrame) and frames1[-1].cursor == "cur_2"

        with client.stream(RacingScope(event="evt_1"), reconnect=False) as s2:
            frames2 = list(s2)
        assert isinstance(frames2[0], EventFrame) and frames2[0].cursor == "cur_3"

        with pytest.raises(StreamDecodeError, match="Content-Encoding"):
            with client.stream(RacingScope(event="evt_1"), reconnect=False):
                pass

        # Fail fast locally when zstd is requested without zstandard installed.
        monkeypatch.setattr("httpx._decoders.SUPPORTED_DECODERS", {"gzip": object()})
        with pytest.raises(BetwatchError, match="zstandard"):
            client.stream(RacingScope(event="evt_1"), compress="zstd")

    assert seen_headers == [("gzip", "gzip"), ("gzip", "gzip"), ("gzip", "gzip")]


def test_stream_defaults_to_zstd_and_decodes_flushed_frames() -> None:
    import httpx
    import zstandard

    from betwatch import Betwatch, EventFrame, RacingScope

    seen: list[tuple[str | None, str | None]] = []

    class FlushedZstdStream(httpx.SyncByteStream):
        def __iter__(self):
            comp = zstandard.ZstdCompressor(level=1).compressobj()
            for payload in (
                b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n',
                b'id: cur_2\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
            ):
                yield comp.compress(payload) + comp.flush(zstandard.COMPRESSOBJ_FLUSH_BLOCK)
            yield comp.flush()

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.params.get("compress"), request.headers.get("accept-encoding")))
        if request.url.params.get("compress") == "zstd":
            return httpx.Response(
                200,
                stream=FlushedZstdStream(),
                headers={
                    "content-type": "text/event-stream",
                    "content-encoding": "zstd",
                },
            )
        return httpx.Response(
            200,
            content=b'id: cur_3\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        assert client.stream_compression == "zstd"
        with client.stream(RacingScope(event="evt_1"), snapshot="none", reconnect=False) as s1:
            frames = list(s1)
        assert isinstance(frames[-1], EventFrame) and frames[-1].cursor == "cur_2"

        # Per-call compress=None explicitly overrides the client's zstd default.
        with client.stream(
            RacingScope(event="evt_1"), snapshot="none", compress=None, reconnect=False
        ) as s2:
            frames2 = list(s2)
        assert isinstance(frames2[0], EventFrame) and frames2[0].cursor == "cur_3"

    assert seen == [("zstd", "zstd"), (None, "zstd, gzip")]


def test_watch_snapshot_property_409_initial_recovery_and_on_resync(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from betwatch import Betwatch, EventFrame, ResyncRequired

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    snap_calls = 0
    stream_calls = 0

    def snap_body(cursor: str) -> bytes:
        return (
            f'{{"stream":{{"cursor":"{cursor}"}},'
            f'"event":{{"id":"evt_1","sport":"thoroughbred","name":"R1",'
            f'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open"}},'
            f'"entrants":[],"markets":[],"odds":[],"coverage":[]}}'
        ).encode()

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal snap_calls, stream_calls
        if request.url.path == "/v2/events/evt_1/snapshot":
            snap_calls += 1
            return httpx.Response(200, content=snap_body(f"cur_{snap_calls}"))
        stream_calls += 1
        if stream_calls == 1:
            # 409 on initial stream open must recover cleanly inside Watch.__enter__.
            return httpx.Response(409, content=b'{"code":"cursor_expired"}')
        if stream_calls == 2:
            return httpx.Response(
                200,
                content=(
                    b'id: cur_2\nevent: ready\ndata: {"cursor":"cur_2"}\n\n'
                    b'id: cur_2b\nevent: event\ndata: {"id":"evt_1","status":"open"}\n\n'
                    b'id: cur_2c\nevent: resync\ndata: {"reason":"cursor_expired"}\n\n'
                ),
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(
            200,
            content=b'id: cur_3b\nevent: event\ndata: {"id":"evt_1","status":"closed"}\n\n',
            headers={"content-type": "text/event-stream"},
        )

    resynced_cursors: list[str | None] = []
    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        watch = client.watch(
            "evt_1",
            on_resync=lambda snap: resynced_cursors.append(
                snap.stream.cursor if snap.stream is not None else None
            ),
        )
        with pytest.raises(RuntimeError, match="context manager"):
            _ = watch.snapshot
        with watch as w:
            assert w.snapshot.stream is not None and w.snapshot.stream.cursor == "cur_2"
            seen_events = []
            for frame in w:
                w.snapshot.apply(frame)
                if isinstance(frame, EventFrame):
                    seen_events.append(frame.cursor)
                    if frame.cursor == "cur_3b":
                        break
            assert w.cursor == "cur_3b"
            assert w.snapshot.event.status == "closed"

    assert seen_events == ["cur_2b", "cur_3b"]
    assert resynced_cursors == ["cur_3"]

    # Flapping server that sends only ready + resync_required must exhaust MAX_CONSECUTIVE_RESYNCS.
    def flap_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/events/evt_1/snapshot":
            return httpx.Response(200, content=snap_body("cur_flap"))
        return httpx.Response(
            200,
            content=(
                b'id: cur_flap\nevent: ready\ndata: {"cursor":"cur_flap"}\n\n'
                b'id: cur_flap\nevent: resync\ndata: {"reason":"cursor_expired"}\n\n'
            ),
            headers={"content-type": "text/event-stream"},
        )

    with Betwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(flap_handler),
    ) as client:
        with pytest.raises(ResyncRequired):
            with client.watch("evt_1") as w:
                list(w)


async def test_async_stream_cancelled_error_closes_cleanly_without_retry() -> None:
    import asyncio

    import httpx

    from betwatch import AsyncBetwatch, RacingScope

    opens = 0
    closed = False

    class BlockingStream(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n'
            await asyncio.sleep(60)

        async def aclose(self) -> None:
            nonlocal closed
            closed = True

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal opens
        opens += 1
        return httpx.Response(
            200,
            stream=BlockingStream(),
            headers={"content-type": "text/event-stream"},
        )

    async with AsyncBetwatch(
        api_key="test_key_0001",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:

        async def runner() -> None:
            async with client.stream(RacingScope(event="evt_1"), reconnect=True) as stream:
                async for _ in stream:
                    pass

        task = asyncio.create_task(runner())
        await asyncio.sleep(0.05)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert opens == 1
    assert closed is True
