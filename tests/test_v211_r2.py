"""Comprehensive tests for the unified v2.11-r2 Racing, Sports & International SDK contract."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime

import httpx
import msgspec
import pytest

from betwatch import (
    AsyncBetwatch,
    Betwatch,
    ChangeTracker,
    EventSnapshot,
    EventSummary,
    MarketFrame,
    RacingScope,
    ScopeSnapshot,
    devig,
    implied_prob,
    overround,
    to_american,
    to_fractional,
)
from betwatch.types.stream import frame_for_event


def _racing_snapshot_json() -> bytes:
    return msgspec.json.encode(
        {
            "stream": {
                "cursor": "cur_AnJ9kL2mP4qR8sT1vW5xY7zA3bC6dE9fG2hJ4kL8mN",
                "event": ["evt_1"],
                "source": [],
                "depth": "top",
            },
            "event": {
                "id": "evt_1",
                "sport": "thoroughbred",
                "name": "Flemington R1",
                "scheduledStartAt": "2026-12-24T04:00:00Z",
                "status": "open",
                "racing": {
                    "raceNumber": 1,
                    "distanceMeters": 1200,
                    "raceClass": "Group 1",
                    "surface": "turf",
                    "placesPaid": 3,
                    "prizeMoney": {"amount": 500000.0, "currency": "AUD"},
                },
                "dividends": [
                    {
                        "pool": "win",
                        "amount": 3.4,
                        "currency": "AUD",
                        "sourceId": "tab-nsw",
                        "entrantIds": ["ent_1"],
                    }
                ],
                "updatedAt": "2026-12-24T03:50:00Z",
            },
            "entrants": [
                {
                    "id": "ent_1",
                    "eventId": "evt_1",
                    "competitorId": "cmp_1",
                    "name": "Pride Of Jenni",
                    "racing": {"number": 1, "barrier": 4, "rider": {"name": "D. Bates"}},
                    "profile": {
                        "form": "1121x",
                        "sex": "mare",
                        "colour": "bay",
                    },
                    "notes": {
                        "preRace": [
                            {
                                "text": "Led throughout last start.",
                                "tag": "eye_catcher",
                                "category": "pace",
                                "phase": "throughout",
                                "kind": "observation",
                                "markerMeters": 400,
                                "run": {
                                    "startsAgo": 1,
                                    "venueName": "Caulfield",
                                    "distanceMeters": 1400,
                                    "scheduledStartAt": "2026-12-10T04:00:00Z",
                                },
                            }
                        ]
                    },
                    "updatedAt": "2026-12-24T03:50:00Z",
                }
            ],
            "markets": [
                {
                    "eventId": "evt_1",
                    "market": "win",
                    "kind": "win",
                    "state": "unsettled",
                },
                {
                    "eventId": "evt_1",
                    "market": "place",
                    "kind": "place",
                    "placesPaid": 3,
                    "state": "unsettled",
                },
            ],
            "odds": [
                {
                    "eventId": "evt_1",
                    "market": "win",
                    "entrantId": "ent_1",
                    "sourceId": "sportsbet",
                    "kind": "fixed",
                    "status": "open",
                    "price": 3.2,
                    "firstSeen": {"price": 3.6, "at": "2026-12-24T01:00:00Z"},
                    "opening": {"price": 3.5, "at": "2026-12-24T00:30:00Z"},
                    "rev": "0000000000000020",
                    "updatedAt": "2026-12-24T03:55:00Z",
                },
                {
                    "eventId": "evt_1",
                    "market": "place",
                    "entrantId": "ent_1",
                    "sourceId": "sportsbet",
                    "kind": "fixed",
                    "placesPaid": 3,
                    "status": "open",
                    "price": 1.6,
                    "opening": {"price": 1.7},
                    "rev": "0000000000000020",
                    "updatedAt": "2026-12-24T03:55:00Z",
                },
                {
                    "eventId": "evt_1",
                    "market": "win",
                    "entrantId": "ent_1",
                    "sourceId": "betfair",
                    "kind": "exchange",
                    "status": "open",
                    "exchange": {
                        "selectionId": 12345,
                        "status": "active",
                        "back": [[3.35, 100.0]],
                        "lay": [[3.4, 50.0]],
                        "last": 3.35,
                        "matched": 5400.5,
                    },
                    "rev": "0000000000000020",
                    "updatedAt": "2026-12-24T03:55:00Z",
                },
            ],
            "coverage": [
                {
                    "eventId": "evt_1",
                    "market": "win",
                    "sourceId": "williamhill",
                    "eachWay": {"places": 4, "fractionNum": 1, "fractionDen": 5},
                    "terms": {"bog": True, "extraPlaces": True, "spAvailable": True},
                    "status": "open",
                    "book": {
                        "active": 8,
                        "priced": 8,
                        "full": True,
                        "fullAt": "2026-12-24T01:00:00Z",
                        "firstFull": [
                            {
                                "entrantId": "ent_1",
                                "price": 3.0,
                                "observedAt": "2026-12-24T01:00:00Z",
                            }
                        ],
                    },
                    "rev": "0000000000000020.00000002",
                    "updatedAt": "2026-12-24T03:55:00Z",
                },
                {
                    "eventId": "evt_1",
                    "market": "win",
                    "sourceId": "betfair",
                    "status": "open",
                    "exchange": {
                        "marketId": "1.234567890",
                        "status": "open",
                        "inPlay": False,
                        "currency": "GBP",
                        "matched": 482310.5,
                        "bspMarket": True,
                        "bspReconciled": False,
                        "baseRate": 5.0,
                        "discountAllowed": True,
                        "crossMatching": True,
                        "betDelay": 0,
                        "version": 1876543210,
                        "complete": True,
                        "runnersVoidable": False,
                        "numberOfWinners": 1,
                        "numberOfRunners": 8,
                        "numberOfActiveRunners": 8,
                    },
                    "rev": "0000000000000020.00000001",
                    "updatedAt": "2026-12-24T03:55:00Z",
                },
            ],
        }
    )


def test_rev_fencing_on_odds_and_coverage_frames() -> None:
    card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)
    assert card.event.racing is not None
    assert card.event.racing.prize_money is not None
    assert card.event.racing.prize_money.amount == 500000.0
    assert card.event.dividends[0].amount == 3.4
    assert card.odds[0].first_seen is not None and card.odds[0].first_seen.price == 3.6
    assert card.odds[0].opening is not None
    assert card.odds[0].opening.price == 3.5
    assert card.odds[0].opening.at == datetime(2026, 12, 24, 0, 30, tzinfo=UTC)
    assert card.odds[1].opening is not None
    assert card.odds[1].opening.price == 1.7 and card.odds[1].opening.at is None
    assert card.odds[2].opening is None

    # Stale older rev (< 0020) and equal rev (== 0020) are ignored!
    stale_odds = frame_for_event(
        "odds",
        "c1",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "status": "open",
                "price": 9.9,
                "rev": "0000000000000010",
            }
        ),
    )
    equal_odds = frame_for_event(
        "odds",
        "c2",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "status": "open",
                "price": 8.8,
                "rev": "0000000000000020",
            }
        ),
    )
    newer_odds = frame_for_event(
        "odds",
        "c3",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "status": "open",
                "price": 3.5,
                "rev": "0000000000000021",
            }
        ),
    )
    assert card.apply(stale_odds) is False
    assert card.apply(equal_odds) is False
    assert card.price("ent_1", "sportsbet") == 3.2
    assert card.apply(newer_odds) is True
    assert card.price("ent_1", "sportsbet") == 3.5

    # Coverage rev fencing + once-only firstFull preservation!
    stale_cov = frame_for_event(
        "coverage",
        "c4",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "williamhill",
                "status": "suspended",
                "rev": "0000000000000019.00000001",
            }
        ),
    )
    assert card.apply(stale_cov) is False
    assert card.coverage[0].status == "open"

    # Subsequent live CoverageFrame omits firstFull; apply() MUST preserve already-captured firstFull!
    later_cov = frame_for_event(
        "coverage",
        "c5",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "williamhill",
                "status": "open",
                "book": {
                    "active": 7,
                    "priced": 7,
                    "full": True,
                    "fullAt": "2026-12-24T01:00:00Z",
                },
                "rev": "0000000000000021.00000003",
            }
        ),
    )
    assert card.apply(later_cov) is True
    assert card.coverage[0].book is not None
    assert card.coverage[0].book.active == 7
    assert card.coverage[0].book.first_full is not None
    assert card.coverage[0].book.first_full[0].price == 3.0


def test_entrant_frame_preserves_profile_and_notes_and_places_paid_no_orphan() -> None:
    card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)

    # SSE EntrantFrame carries no profile or notes; both must be preserved!
    entrant_update = frame_for_event(
        "entrant",
        "c1",
        msgspec.json.encode(
            {
                "id": "ent_1",
                "eventId": "evt_1",
                "competitorId": "cmp_1",
                "name": "Pride Of Jenni",
                "racing": {"number": 1, "barrier": 4, "rider": {"name": "C. Newitt"}},
            }
        ),
    )
    assert card.apply(entrant_update) is True
    assert card.entrants[0].racing.rider is not None
    assert card.entrants[0].racing.rider.name == "C. Newitt"
    assert card.entrants[0].profile is not None
    assert card.entrants[0].profile.form == "1121x"
    assert card.entrants[0].notes is not None
    assert card.entrants[0].notes.pre_race[0].tag == "eye_catcher"
    assert card.entrants[0].notes.pre_race[0].kind == "observation"
    assert card.entrants[0].notes.pre_race[0].marker_meters == 400
    assert card.entrants[0].notes.pre_race[0].run is not None
    assert card.entrants[0].notes.pre_race[0].run.distance_meters == 1400

    # MarketFrame updates canonical placesPaid 3 -> 2
    mkt_frame = frame_for_event(
        "market",
        "c2",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "place",
                "kind": "place",
                "placesPaid": 2,
                "state": "unsettled",
            }
        ),
    )
    assert isinstance(mkt_frame, MarketFrame)
    assert card.apply(mkt_frame) is True
    place_market = next(m for m in card.markets if m.market == "place")
    assert place_market.places_paid == 2

    # Late scratching changes placesPaid 3 -> 2 on place quote: same natural key, ZERO orphans!
    place_update = frame_for_event(
        "odds",
        "c3",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "place",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "placesPaid": 2,
                "status": "open",
                "price": 1.85,
                "rev": "0000000000000025",
            }
        ),
    )
    assert card.apply(place_update) is True
    place_quotes = card.quotes("ent_1", market="place")
    assert len(place_quotes) == 1
    assert place_quotes[0].price == 1.85
    assert place_quotes[0].places_paid == 2


def test_domain_aware_event_status_folding_racing_vs_sports() -> None:
    # 1. Racing event: in_progress suspends fixed/tote (price -> last_price) but keeps exchange LIVE!
    racing_card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)
    assert racing_card.event.is_racing is True
    assert racing_card.price("ent_1", "sportsbet") == 3.2
    assert racing_card.price("ent_1", "betfair") == 3.35
    assert racing_card.best_price("ent_1") == 3.35

    in_play = frame_for_event(
        "event",
        "c1",
        msgspec.json.encode(
            {
                "id": "evt_1",
                "status": "in_progress",
                "scheduledStartAt": "2026-12-24T04:00:00Z",
                "actualStartAt": "2026-12-24T04:01:12Z",
            }
        ),
    )
    assert racing_card.apply(in_play) is True
    assert racing_card.event.actual_start_at == datetime(2026, 12, 24, 4, 1, 12, tzinfo=UTC)
    sb_win = next(q for q in racing_card.odds if q.source_id == "sportsbet" and q.market == "win")
    bf_win = next(q for q in racing_card.odds if q.source_id == "betfair" and q.market == "win")
    assert sb_win.status == "suspended" and sb_win.price is None and sb_win.last_price == 3.2
    assert bf_win.status == "open" and bf_win.best_back == 3.35
    assert [q.source_id for q in racing_card.quotes("ent_1")] == ["betfair"]

    # Racing event -> final: settles ALL quotes including exchange and clears back/lay ladders!
    final_frame = frame_for_event(
        "event",
        "c2",
        msgspec.json.encode({"id": "evt_1", "status": "final"}),
    )
    assert racing_card.apply(final_frame) is True
    bf_win = next(q for q in racing_card.odds if q.source_id == "betfair" and q.market == "win")
    assert bf_win.status == "settled"
    assert bf_win.best_back is None and bf_win.best_lay is None
    assert bf_win.last_traded == 3.35
    assert racing_card.quotes("ent_1") == []

    # 2. Sports fixture with clean market keys (no trailing pipes): in_progress keeps BOTH LIVE!
    sports_card = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": {"cursor": "cur_s1", "event": ["evt_epl"]},
                "event": {
                    "id": "evt_epl",
                    "sport": "soccer",
                    "name": "Arsenal vs Chelsea",
                    "scheduledStartAt": "2026-12-26T15:00:00Z",
                    "status": "open",
                    "fixture": {
                        "format": "teams",
                        "competition": {
                            "id": "cpn_epl",
                            "key": "epl",
                            "name": "Premier League",
                            "region": "gb",
                        },
                        "homeId": "cmp_ars",
                        "awayId": "cmp_che",
                    },
                },
                "participants": [
                    {"id": "cmp_ars", "kind": "team", "name": "Arsenal", "shortName": "ARS"},
                    {"id": "cmp_che", "kind": "team", "name": "Chelsea", "shortName": "CHE"},
                ],
                "markets": [
                    {
                        "eventId": "evt_epl",
                        "market": "match_result",
                        "kind": "match_result",
                        "period": "regulation",
                        "group": "main",
                        "label": "Match Result",
                        "main": True,
                        "state": "unsettled",
                        "outcomes": [
                            {
                                "key": "home",
                                "label": "Arsenal",
                                "side": "home",
                                "competitorId": "cmp_ars",
                            },
                            {"key": "draw", "label": "Draw", "side": "draw"},
                            {
                                "key": "away",
                                "label": "Chelsea",
                                "side": "away",
                                "competitorId": "cmp_che",
                            },
                        ],
                    }
                ],
                "odds": [
                    {
                        "eventId": "evt_epl",
                        "market": "match_result",
                        "outcomeKey": "home",
                        "sourceId": "williamhill",
                        "kind": "fixed",
                        "status": "open",
                        "price": 2.1,
                        "rev": "0000000000000001",
                    },
                    {
                        "eventId": "evt_epl",
                        "market": "match_result",
                        "outcomeKey": "home",
                        "sourceId": "betfair",
                        "kind": "exchange",
                        "status": "open",
                        "exchange": {
                            "selectionId": 47972,
                            "status": "active",
                            "back": [[2.12, 1840.5]],
                            "lay": [[2.14, 950.0]],
                            "last": 2.12,
                            "matched": 842150.25,
                        },
                        "rev": "0000000000000001",
                    },
                ],
                "coverage": [],
            }
        ),
        type=EventSnapshot,
    )
    assert sports_card.event.is_racing is False
    assert sports_card.event.fixture is not None and sports_card.event.fixture.format == "teams"
    mkt = "match_result"
    assert sports_card.best_price("home", market=mkt) == 2.12
    assert sports_card.price("home", "williamhill", market=mkt) == 2.1

    kickoff = frame_for_event(
        "event",
        "cs1",
        msgspec.json.encode(
            {
                "id": "evt_epl",
                "status": "in_progress",
                "actualStartAt": "2026-12-26T15:00:05Z",
            }
        ),
    )
    assert sports_card.apply(kickoff) is True
    # Live in-play sports: bookmaker AND exchange quotes remain tradable!
    assert {q.source_id for q in sports_card.quotes("home", market=mkt)} == {
        "williamhill",
        "betfair",
    }
    assert sports_card.price("home", "williamhill", market=mkt) == 2.1

    # Sports closed suspends both!
    fulltime = frame_for_event(
        "event", "cs2", msgspec.json.encode({"id": "evt_epl", "status": "closed"})
    )
    assert sports_card.apply(fulltime) is True
    assert sports_card.quotes("home", market=mkt) == []


def test_scope_snapshot_apply_and_quotes() -> None:
    base = json.loads(_racing_snapshot_json())
    scope_payload = {
        "stream": base["stream"],
        "events": [base["event"]],
        "entrants": base["entrants"],
        "markets": base["markets"],
        "odds": base["odds"],
        "coverage": base["coverage"],
    }
    snap = msgspec.json.decode(msgspec.json.encode(scope_payload), type=ScopeSnapshot)
    assert len(snap.quotes("evt_1", "ent_1")) == 2

    # Rev fencing works on ScopeSnapshot too.
    stale = frame_for_event(
        "odds",
        "c1",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "status": "open",
                "price": 9.0,
                "rev": "0000000000000005",
            }
        ),
    )
    assert snap.apply(stale) is False
    assert snap.quotes("evt_1", "ent_1", source="sportsbet")[0].price == 3.2

    # MarketFrame + EntrantFrame (profile & notes preserved) + EventFrame folding.
    assert (
        snap.apply(
            frame_for_event(
                "market",
                "c2",
                msgspec.json.encode(
                    {
                        "eventId": "evt_1",
                        "market": "place",
                        "kind": "place",
                        "placesPaid": 2,
                        "state": "unsettled",
                    }
                ),
            )
        )
        is True
    )
    assert (
        snap.apply(
            frame_for_event(
                "entrant",
                "c3",
                msgspec.json.encode(
                    {
                        "id": "ent_1",
                        "eventId": "evt_1",
                        "competitorId": "cmp_1",
                        "name": "Pride Of Jenni",
                        "scratched": True,
                        "racing": {"number": 1},
                    }
                ),
            )
        )
        is True
    )
    assert snap.entrants[0].scratched is True
    assert snap.entrants[0].profile is not None and snap.entrants[0].profile.form == "1121x"
    assert snap.entrants[0].notes is not None and len(snap.entrants[0].notes.pre_race) == 1

    assert (
        snap.apply(
            frame_for_event(
                "event", "c4", msgspec.json.encode({"id": "evt_1", "status": "in_progress"})
            )
        )
        is True
    )
    assert [q.source_id for q in snap.quotes("evt_1", "ent_1")] == ["betfair"]


def test_events_summary_sources_filters_and_main_only() -> None:
    summary_body = msgspec.json.encode(
        {
            "event": {
                "id": "evt_1",
                "sport": "thoroughbred",
                "name": "Flemington R1",
                "scheduledStartAt": "2026-12-24T04:00:00Z",
                "status": "open",
                "racing": {"raceNumber": 1},
            },
            "entrants": [],
            "markets": [{"eventId": "evt_1", "market": "win", "kind": "win", "state": "unsettled"}],
            "summary": [
                {
                    "entrantId": "ent_1",
                    "name": "Pride Of Jenni",
                    "number": 1,
                    "prices": [
                        {
                            "market": "win",
                            "kind": "fixed",
                            "best": 3.4,
                            "bestSourceIds": ["sportsbet", "ladbrokes"],
                            "median": 3.2,
                            "sourceCount": 5,
                            "latestCheckedAt": "2026-12-24T03:59:50Z",
                            "oldestCheckedAt": "2026-12-24T03:59:10Z",
                        }
                    ],
                }
            ],
            "maxAge": 0,
        }
    )
    sources_body = msgspec.json.encode(
        {
            "items": [
                {
                    "id": "ladbrokes-gb",
                    "brand": "ladbrokes",
                    "name": "Ladbrokes",
                    "kind": "bookmaker",
                    "region": "gb",
                    "currency": "GBP",
                    "pricingGroup": "entain",
                    "status": "active",
                }
            ]
        }
    )
    seen: list[tuple[str, dict[str, str]]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, dict(request.url.params)))
        if request.url.path == "/v2/sources":
            return httpx.Response(200, content=sources_body, headers={"X-RateLimit-Cost": "1"})
        return httpx.Response(200, content=summary_body, headers={"X-RateLimit-Cost": "1"})

    with Betwatch(
        api_key="test_key",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        res = client.events.summary(
            "evt_1",
            kind="fixed",
            market=["win", "place"],
            main_only=True,
            max_age=0,
            include=["profile", "notes"],
        )
        src = client.sources.list(region="gb", kind="bookmaker", pricing_group="entain")
        assert client.rate_limit is not None and client.rate_limit.cost == 1
        stream = client.stream(RacingScope(sport="soccer", main_only=True), snapshot="none")
        assert stream._params["mainOnly"] is True

    assert isinstance(res, EventSummary)
    assert res.max_age == 0
    assert res.summary[0].prices[0].best_source_ids == ["sportsbet", "ladbrokes"]
    assert src[0].status == "active"
    assert seen == [
        (
            "/v2/events/evt_1/summary",
            {
                "market": "win,place",
                "mainOnly": "true",
                "kind": "fixed",
                "maxAge": "0",
                "include": "profile,notes",
            },
        ),
        (
            "/v2/sources",
            {"region": "gb", "kind": "bookmaker", "pricingGroup": "entain"},
        ),
    ]


async def test_events_summary_async() -> None:
    summary_body = msgspec.json.encode(
        {
            "event": {
                "id": "evt_1",
                "sport": "thoroughbred",
                "name": "Flemington R1",
                "scheduledStartAt": "2026-12-24T04:00:00Z",
                "status": "open",
            },
            "markets": [],
            "summary": [],
            "maxAge": 120,
        }
    )

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v2/events/evt_1/summary"
        return httpx.Response(200, content=summary_body)

    async with AsyncBetwatch(
        api_key="test_key",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        res = await client.events.summary("evt_1")
    assert res.max_age == 120


def test_change_tracker_handles_market_frame_and_coverage_exchange() -> None:
    tracker = ChangeTracker()
    m1 = frame_for_event(
        "market",
        "c1",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "place",
                "kind": "place",
                "placesPaid": 3,
                "state": "unsettled",
            }
        ),
    )
    m2 = frame_for_event(
        "market",
        "c2",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "place",
                "kind": "place",
                "placesPaid": 2,
                "state": "unsettled",
            }
        ),
    )
    assert tracker.changed(m1) is True
    assert tracker.changed(m1) is False
    assert tracker.changed(m2) is True

    cov1 = frame_for_event(
        "coverage",
        "c3",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "open",
                "exchange": {
                    "status": "open",
                    "inPlay": False,
                    "currency": "GBP",
                    "matched": 100.0,
                },
            }
        ),
    )
    cov2 = frame_for_event(
        "coverage",
        "c4",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "open",
                "exchange": {"status": "open", "inPlay": True, "currency": "GBP", "matched": 150.0},
            }
        ),
    )
    assert tracker.changed(cov1) is True
    assert tracker.changed(cov1) is False
    assert tracker.changed(cov2) is True


def test_zero_wire_odds_math_helpers() -> None:
    # American conversion
    assert to_american(2.0) == 100
    assert to_american(2.5) == 150
    assert to_american(3.2) == 220
    assert to_american(1.5) == -200
    assert to_american(1.9090909) == -110

    # Fractional conversion
    assert to_fractional(2.0) == "1/1"
    assert to_fractional(2.5) == "3/2"
    assert to_fractional(1.5) == "1/2"
    assert to_fractional(3.2) == "11/5"

    # Implied probability & overround
    assert math.isclose(implied_prob(2.0), 0.5)
    assert math.isclose(implied_prob(4.0), 0.25)
    assert math.isclose(overround([2.0, 2.0]), 0.0, abs_tol=1e-12)
    assert math.isclose(overround([1.91, 1.91]), 2.0 / 1.91 - 1.0, rel_tol=1e-9)

    # Devig: proportional & power
    prop = devig([1.91, 1.91])
    assert math.isclose(sum(prop), 1.0)
    assert math.isclose(prop[0], 0.5) and math.isclose(prop[1], 0.5)

    # Favorite-longshot bias: power devig assigns higher fair probability to the favorite
    # and lower probability to the longshot than proportional normalization.
    asym = [1.3, 4.0]
    p_prop = devig(asym, method="proportional")
    p_pow = devig(asym, method="power")
    assert math.isclose(sum(p_pow), 1.0, abs_tol=1e-9)
    assert p_pow[0] > p_prop[0] and p_pow[1] < p_prop[1]

    # Validation
    for bad in (0.0, 1.0, -2.5, float("inf"), float("nan")):
        with pytest.raises(ValueError):
            to_american(bad)
        with pytest.raises(ValueError):
            to_fractional(bad)
    with pytest.raises(ValueError):
        overround([])
    with pytest.raises(ValueError):
        devig([])
