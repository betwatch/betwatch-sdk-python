"""`client.runners` and the form fields that ship with it."""

from __future__ import annotations

import asyncio
from datetime import date
from typing import Any

import httpx
import pytest

from betwatch import AsyncBetwatch, Betwatch, UnavailableReasons

RACE = {
    "eventId": "evt_1",
    "name": "Shepparton R1",
    "sport": "greyhound",
    "scheduledStartAt": "2026-12-31T00:27:00Z",
}
PRICED = RACE | {
    "unpricedRunners": 1,
    "runners": [
        {
            "rank": 1,
            "number": 4,
            "name": "Sams Magic",
            "entrantId": "ent_1",
            "competitorId": "cmp_1",
            "price": 1.28,
            "best": 1.3,
            "bestSourceIds": ["bet365"],
            "sourceCount": 2,
            "checkedAt": "2026-12-30T09:30:23.938Z",
            "starts": [
                {"date": "2026-12-19", "finish": 2, "runTime": 28.61, "firstSplit": 4.02},
                {"date": "2026-12-09", "reported": True},
            ],
        }
    ],
}
UNPRICED = RACE | {
    "eventId": "evt_2",
    "unavailable": {
        "kind": "exchange",
        "reason": "placeholder",
        "newestCheckedAt": "2026-12-30T12:08:24Z",
    },
}
NEW_REASON = RACE | {"eventId": "evt_3", "unavailable": {"kind": "fixed", "reason": "on_strike"}}


def _two_pages(sent: list[dict[str, str]]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/runners"
        params = dict(request.url.params)
        sent.append(params)
        if "after" in params:
            return httpx.Response(200, json={"items": [UNPRICED, NEW_REASON]})
        return httpx.Response(200, json={"items": [PRICED], "next": "lst_2"})

    return httpx.MockTransport(handle)


@pytest.mark.parametrize("use_async", [False, True])
def test_iter_repeats_every_argument_on_each_page(use_async: bool) -> None:
    """The cursor does not carry top or starts, so page two must send them again."""
    sent: list[dict[str, str]] = []
    query: dict[str, Any] = {
        "date": date(2026, 12, 31),
        "timezone": "Australia/Brisbane",
        "sport": ["greyhound", "harness"],
        "top": 2,
        "starts": 5,
        "max_age": 0,
        "limit": 1,
    }

    async def collect() -> list[Any]:
        async with AsyncBetwatch(api_key="k", transport=_two_pages(sent)) as client:
            return [race async for race in client.runners.iter(**query)]

    if use_async:
        races = asyncio.run(collect())
    else:
        with Betwatch(api_key="k", transport=_two_pages(sent)) as client:
            races = list(client.runners.iter(**query))

    first = {
        "date": "2026-12-31",
        "timezone": "Australia/Brisbane",
        "sport": "greyhound,harness",
        "top": "2",
        "starts": "5",
        "maxAge": "0",
        "limit": "1",
    }
    assert sent == [first, first | {"after": "lst_2"}]

    priced, unpriced, new_reason = races
    favourite = priced.runners[0]
    assert (favourite.name, favourite.price, favourite.best) == ("Sams Magic", 1.28, 1.3)
    assert priced.unpriced_runners == 1 and priced.unavailable is None
    assert favourite.starts[0].run_time == 28.61 and favourite.starts[0].first_split == 4.02
    assert favourite.starts[1].reported and favourite.starts[1].finish is None
    assert unpriced.runners == []
    assert unpriced.unavailable is not None and new_reason.unavailable is not None
    assert unpriced.unavailable.reason == UnavailableReasons.PLACEHOLDER
    assert new_reason.unavailable.reason == "unknown"


def test_form_reports_hidden_history_and_form_guide_runs() -> None:
    body = {
        "items": [
            {
                "eventId": "evt_1",
                "entrantId": "ent_1",
                "scheduledStartAt": "2026-12-16T13:29:00Z",
                "raceNumber": 10,
                "number": 3,
                "distanceMeters": 480,
                "finish": 4,
                "fieldSize": 6,
                "startingPrice": 4.2,
                "winningMargin": 4.85,
                "runTime": 29.4,
                "winnerTime": 29.06,
                "firstSplit": 3.7,
                "settlingPosition": 5,
                "weightKg": 31.2,
                "winner": "Kits Smacker",
                "trackCondition": "NORMAL",
            }
        ],
        "reportedRuns": [
            {
                "date": "2026-12-02",
                "trial": True,
                "venue": "KILK",
                "class": "T3",
                "distanceMeters": None,
                "finish": None,
                "fieldSize": None,
                "startingPrice": None,
                "winningMargin": None,
                "winnerTime": 29.9,
            }
        ],
        "historyLimited": True,
        "historyFrom": "2026-12-23T00:00:00Z",
    }
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=body))
    with Betwatch(api_key="k", transport=transport) as client:
        form = client.competitors.form("cmp_1")

    run = form[0]
    assert (run.run_time, run.winner_time, run.first_split) == (29.4, 29.06, 3.7)
    assert (run.settling_position, run.weight_kg) == (5, 31.2)
    assert (run.winner, run.track_condition) == ("Kits Smacker", "NORMAL")
    reported = form.reported_runs[0]
    assert reported.trial and reported.class_ == "T3" and reported.winner_time == 29.9
    assert form.history_limited and form.history_from is not None
    assert form.history_from.day == 23
