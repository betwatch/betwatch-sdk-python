"""`rollup` must reach every request a watch makes, or the card mixes two ladders."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from betwatch import (
    AsyncBetwatch,
    Betwatch,
    RacingScope,
    SourceStatuses,
    StreamContinuation,
)


class Api:
    """Echoes `rollup` on the continuation, as the API does. The first stream resyncs."""

    def __init__(self, *, resync: bool = False) -> None:
        self.sent: list[tuple[str, str | None]] = []
        self._streams = [b'id: cur_2\nevent: sync\ndata: {"cursor":"cur_2"}\n\n']
        if resync:
            self._streams.insert(0, b'id: r\nevent: resync\ndata: {"reason":"stream_reset"}\n\n')

    def __call__(self, request: httpx.Request) -> httpx.Response:
        rollup = request.url.params.get("rollup")
        self.sent.append((request.url.path, rollup))
        if request.url.path == "/v2/stream":
            content = self._streams.pop(0) if len(self._streams) > 1 else self._streams[0]
            return httpx.Response(
                200, content=content, headers={"content-type": "text/event-stream"}
            )
        stream: dict[str, object] = {"cursor": "cur_1", "event": ["evt_1"]}
        if rollup:
            stream["rollup"] = float(rollup)
        event = {
            "id": "evt_1",
            "sport": "thoroughbred",
            "name": "R1",
            "scheduledStartAt": "2026-08-15T04:00:00Z",
            "status": "open",
        }
        body: dict[str, object] = {"stream": stream}
        if request.url.path == "/v2/events/snapshot":
            body["events"] = [event]
        else:
            body["event"] = event
        return httpx.Response(200, content=json.dumps(body).encode())


EVENT, SCOPE, STREAM = "/v2/events/evt_1/snapshot", "/v2/events/snapshot", "/v2/stream"


@pytest.mark.parametrize("path", [EVENT, SCOPE])
@pytest.mark.parametrize("use_async", [False, True])
def test_watch_keeps_rollup_through_a_resync(path: str, use_async: bool) -> None:
    api = Api(resync=True)

    async def run() -> None:
        async with AsyncBetwatch(api_key="k", transport=httpx.MockTransport(api)) as client:
            watch = (
                client.watch("evt_1", rollup=0.51)
                if path == EVENT
                else client.watch_scope(RacingScope(event="evt_1"), rollup=0.51)
            )
            async with watch as live:
                await anext(aiter(live))

    if use_async:
        asyncio.run(run())
    else:
        with Betwatch(api_key="k", transport=httpx.MockTransport(api)) as client:
            watch = (
                client.watch("evt_1", rollup=0.51)
                if path == EVENT
                else client.watch_scope(RacingScope(event="evt_1"), rollup=0.51)
            )
            with watch as live:
                next(iter(live))
    assert api.sent == [(path, "0.51"), (STREAM, "0.51")] * 2


def test_rollup_survives_follow_and_resume() -> None:
    api = Api()
    with Betwatch(api_key="k", transport=httpx.MockTransport(api)) as client:
        card = client.events.snapshot("evt_1", rollup=5)
        with client.follow(card) as live:
            next(iter(live))
            saved = live.continuation
        assert saved is not None and saved.rollup == 5
        assert saved.url is not None and "rollup=5" in saved.url
        with client.follow(StreamContinuation.from_json(saved.to_json())) as live:
            next(iter(live))
        with client.follow(client.events.snapshot("evt_1")) as live:
            next(iter(live))
        with client.stream(RacingScope(event="evt_1"), rollup=2) as live:
            next(iter(live))
    assert [(path, float(value) if value else None) for path, value in api.sent] == [
        (EVENT, 5),
        (STREAM, 5),
        (STREAM, 5),
        (EVENT, None),
        (STREAM, None),
        (STREAM, 2),
    ]


def test_source_carries_rates_and_degraded_status() -> None:
    body = {
        "items": [
            {
                "id": "betfair",
                "brand": "betfair",
                "name": "Betfair",
                "kind": "exchange",
                "currency": "GBP",
                "exchangeRates": {"AUD": 1.97, "EUR": 1.15},
                "status": "degraded",
            },
            {"id": "tab", "brand": "tab", "name": "TAB", "kind": "bookmaker", "status": "active"},
        ]
    }
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    with Betwatch(api_key="k", transport=transport) as client:
        betfair, tab = client.sources.list()
    assert betfair.status == SourceStatuses.DEGRADED
    assert betfair.exchange_rates["AUD"] == 1.97
    assert tab.exchange_rates == {}
