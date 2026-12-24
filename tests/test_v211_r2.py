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

    # Stale older rev (< 0020) is ignored; identical equal-rev is a no-op;
    # changed payload at equal rev (== 0020, e.g. suspended -> open) IS accepted!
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
    identical_equal_odds = frame_for_event(
        "odds",
        "c2a",
        msgspec.json.encode(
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
            }
        ),
    )
    changed_equal_odds = frame_for_event(
        "odds",
        "c2b",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "sportsbet",
                "kind": "fixed",
                "status": "open",
                "price": 3.3,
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
    assert card.apply(identical_equal_odds) is False
    assert card.price("ent_1", "sportsbet") == 3.2
    assert card.apply(changed_equal_odds) is True
    assert card.price("ent_1", "sportsbet") == 3.3
    assert card.apply(newer_odds) is True
    assert card.price("ent_1", "sportsbet") == 3.5

    # Coverage rev fencing + once-only firstFull preservation + exchange metadata preservation!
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

    # Live Betfair CoverageFrame omitting exchange MUST preserve snapshot's coverage.exchange!
    bf_cov_without_exchange = frame_for_event(
        "coverage",
        "c6",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "suspended",
                "rev": "0000000000000021.00000002",
            }
        ),
    )
    assert card.apply(bf_cov_without_exchange) is True
    bf_cov = next(c for c in card.coverage if c.source_id == "betfair")
    assert bf_cov.status == "suspended"
    assert bf_cov.exchange is not None
    assert bf_cov.exchange.currency == "GBP"
    assert bf_cov.exchange.market_id == "1.234567890"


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
    # EventFrame folding: in_progress keeps exchange live for active runner
    assert (
        snap.apply(
            frame_for_event(
                "event", "c4", msgspec.json.encode({"id": "evt_1", "status": "in_progress"})
            )
        )
        is True
    )
    assert [q.source_id for q in snap.quotes("evt_1", "ent_1")] == ["betfair"]

    # EntrantFrame scratching preserves profile/notes AND hides quotes immediately!
    runner_before = snap.entrants[0]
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
    assert snap.quotes("evt_1", "ent_1") == []
    assert snap.quotes("evt_1", runner_before) == []
    assert snap.quotes("evt_1") == []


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
            return httpx.Response(
                200,
                content=sources_body,
                headers={"X-RateLimit-Cost": "1", "X-API-Version": "2026.12.24.3"},
            )
        return httpx.Response(
            200,
            content=summary_body,
            headers={"X-RateLimit-Cost": "1", "X-API-Version": "2026.12.24.3"},
        )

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
        assert client.api_version == "2026.12.24.3"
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

    # Fractional conversion (including near-1.0 clamp so numerator is never 0)
    assert to_fractional(2.0) == "1/1"
    assert to_fractional(2.5) == "3/2"
    assert to_fractional(1.5) == "1/2"
    assert to_fractional(3.2) == "11/5"
    assert to_fractional(1.001) == "1/100"
    assert to_fractional(1.001, max_denominator=1000) == "1/1000"
    assert to_fractional(1.00001, max_denominator=50) == "1/50"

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


@pytest.mark.parametrize("flag", ["scratched", "vacant", "omitted"])
def test_scratched_vacant_omitted_runners_excluded_across_helpers(flag: str) -> None:
    card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)
    stale_runner = card.entrants[0]
    assert card.price(stale_runner, "sportsbet") == 3.2
    assert card.best_price(stale_runner) == 3.35
    assert card.lowest_price(stale_runner) == 3.2
    assert len(card.quotes()) == 2

    update = frame_for_event(
        "entrant",
        "c_ent",
        msgspec.json.encode(
            {
                "id": "ent_1",
                "eventId": "evt_1",
                "competitorId": "cmp_1",
                "name": "Pride Of Jenni",
                flag: True,
                "racing": {"number": 1},
                "updatedAt": "2026-12-24T03:56:00Z",
            }
        ),
    )
    assert card.apply(update) is True
    assert card.quotes() == []
    assert card.quotes("ent_1") == []
    assert card.quotes(stale_runner) == []
    assert card.price("ent_1", "sportsbet") is None
    assert card.price(stale_runner, "sportsbet") is None
    assert card.best_price("ent_1") is None
    assert card.best_price(stale_runner) is None
    assert card.lowest_price("ent_1") is None
    assert card.lowest_price(stale_runner) is None

    # ScopeSnapshot resolves both stale Event and stale Entrant objects against current state.
    base = json.loads(_racing_snapshot_json())
    snap = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": base["stream"],
                "events": [base["event"]],
                "entrants": base["entrants"],
                "markets": base["markets"],
                "odds": base["odds"],
                "coverage": base["coverage"],
            }
        ),
        type=ScopeSnapshot,
    )
    stale_event = snap.events[0]
    stale_scope_runner = snap.entrants[0]
    assert len(snap.quotes(stale_event, stale_scope_runner)) == 2
    assert snap.apply(update) is True
    assert snap.quotes(stale_event) == []
    assert snap.quotes(stale_event, stale_scope_runner) == []
    assert snap.quotes("evt_1", "ent_1") == []


def test_event_folding_in_progress_interim_final_and_incoming_odds_and_updated_at_guard() -> None:
    card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)

    # Normal racing lifecycle: open -> in_progress -> interim -> final
    assert (
        card.apply(
            frame_for_event(
                "event",
                "c1",
                msgspec.json.encode(
                    {
                        "id": "evt_1",
                        "status": "in_progress",
                        "actualStartAt": "2026-12-24T04:00:30Z",
                        "updatedAt": "2026-12-24T04:00:30Z",
                    }
                ),
            )
        )
        is True
    )
    sb_win = next(q for q in card.odds if q.source_id == "sportsbet" and q.market == "win")
    assert sb_win.status == "suspended" and sb_win.price is None and sb_win.last_price == 3.2

    # Delayed open fixed OddsFrame arriving during in_progress is immediately folded to suspended!
    delayed_fixed = frame_for_event(
        "odds",
        "c1b",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "ladbrokes",
                "kind": "fixed",
                "status": "open",
                "price": 3.4,
                "rev": "0000000000000025",
            }
        ),
    )
    assert card.apply(delayed_fixed) is True
    lb_win = next(q for q in card.odds if q.source_id == "ladbrokes" and q.market == "win")
    assert lb_win.status == "suspended" and lb_win.price is None and lb_win.last_price == 3.4
    assert card.price("ent_1", "ladbrokes") is None

    # Stale out-of-order EventFrame (older updatedAt) MUST NOT regress in_progress -> open!
    stale_ev = frame_for_event(
        "event",
        "c1c",
        msgspec.json.encode(
            {
                "id": "evt_1",
                "status": "open",
                "updatedAt": "2026-12-24T03:59:00Z",
            }
        ),
    )
    assert card.apply(stale_ev) is False
    assert card.event.status == "in_progress"

    # in_progress -> interim -> final settles previously suspended fixed/tote quotes too!
    assert (
        card.apply(
            frame_for_event(
                "event",
                "c2",
                msgspec.json.encode(
                    {
                        "id": "evt_1",
                        "status": "interim",
                        "updatedAt": "2026-12-24T04:02:00Z",
                    }
                ),
            )
        )
        is True
    )
    bf_win = next(q for q in card.odds if q.source_id == "betfair" and q.market == "win")
    assert bf_win.status == "suspended" and bf_win.best_back is None and bf_win.best_lay is None

    assert (
        card.apply(
            frame_for_event(
                "event",
                "c3",
                msgspec.json.encode(
                    {
                        "id": "evt_1",
                        "status": "final",
                        "updatedAt": "2026-12-24T04:05:00Z",
                    }
                ),
            )
        )
        is True
    )
    for quote in card.odds:
        assert quote.status == "settled"
        assert quote.price is None
        assert quote.best_back is None and quote.best_lay is None
    sb_win = next(q for q in card.odds if q.source_id == "sportsbet" and q.market == "win")
    assert sb_win.last_price == 3.2

    # Delayed open OddsFrame arriving after final is folded straight to settled!
    delayed_after_final = frame_for_event(
        "odds",
        "c4",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": "tab",
                "kind": "fixed",
                "status": "open",
                "price": 3.1,
                "rev": "0000000000000030",
            }
        ),
    )
    assert card.apply(delayed_after_final) is True
    tab_win = next(q for q in card.odds if q.source_id == "tab")
    assert tab_win.status == "settled" and tab_win.price is None and tab_win.last_price == 3.1

    # Stale EntrantFrame (older updatedAt) MUST NOT regress entrant state!
    stale_ent = frame_for_event(
        "entrant",
        "c5",
        msgspec.json.encode(
            {
                "id": "ent_1",
                "eventId": "evt_1",
                "competitorId": "cmp_1",
                "name": "Pride Of Jenni",
                "scratched": True,
                "racing": {"number": 1},
                "updatedAt": "2026-12-24T03:40:00Z",
            }
        ),
    )
    assert card.apply(stale_ent) is False
    assert card.entrants[0].scratched is False


def test_withdrawn_tombstone_rev_guard_prevents_resurrection() -> None:
    card = msgspec.json.decode(_racing_snapshot_json(), type=EventSnapshot)

    # 1. Withdrawal with explicit rev prevents resurrection by older, equal, or rev-less frames.
    assert (
        card.apply(
            frame_for_event(
                "odds",
                "c1",
                msgspec.json.encode(
                    {
                        "eventId": "evt_1",
                        "market": "win",
                        "entrantId": "ent_1",
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "withdrawn",
                        "rev": "0000000000000025",
                    }
                ),
            )
        )
        is True
    )
    assert card.price("ent_1", "sportsbet") is None
    for stale_rev in ("0000000000000020", "0000000000000025", None):
        payload: dict[str, object] = {
            "eventId": "evt_1",
            "market": "win",
            "entrantId": "ent_1",
            "sourceId": "sportsbet",
            "kind": "fixed",
            "status": "open",
            "price": 3.9,
        }
        if stale_rev is not None:
            payload["rev"] = stale_rev
        assert card.apply(frame_for_event("odds", "c_stale", msgspec.json.encode(payload))) is False
    assert card.price("ent_1", "sportsbet") is None

    # Genuine re-listing with strictly newer rev succeeds!
    assert (
        card.apply(
            frame_for_event(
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
                        "price": 3.8,
                        "rev": "0000000000000026",
                    }
                ),
            )
        )
        is True
    )
    assert card.price("ent_1", "sportsbet") == 3.8

    # 2. Withdrawal WITHOUT rev still records held rev (0026) so pre-withdrawal frames cannot resurrect!
    assert (
        card.apply(
            frame_for_event(
                "odds",
                "c3",
                msgspec.json.encode(
                    {
                        "eventId": "evt_1",
                        "market": "win",
                        "entrantId": "ent_1",
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "withdrawn",
                    }
                ),
            )
        )
        is True
    )
    assert (
        card.apply(
            frame_for_event(
                "odds",
                "c4",
                msgspec.json.encode(
                    {
                        "eventId": "evt_1",
                        "market": "win",
                        "entrantId": "ent_1",
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "open",
                        "price": 3.8,
                        "rev": "0000000000000026",
                    }
                ),
            )
        )
        is False
    )
    assert card.price("ent_1", "sportsbet") is None


def test_stream_continuation_depth_unknown_follow_trimming_and_scope_merge() -> None:
    from betwatch import StreamContinuation
    from betwatch._base_client import decode_model

    # 1. Unknown StreamContinuation.depth decodes cleanly to "unknown" (never crashes decode).
    raw = json.loads(_racing_snapshot_json())
    raw["stream"]["depth"] = "level3_future"
    decoded = decode_model("/v2/events/evt_1/snapshot", msgspec.json.encode(raw), EventSnapshot)
    assert decoded.stream.depth == "unknown"
    restored = StreamContinuation.from_json(b'{"cursor":"cur_1","depth":"level3_future"}')
    assert restored.depth == "unknown"

    with Betwatch(api_key="test_key", base_url="http://localhost:8888") as client:
        stream = client.follow(decoded)
        assert stream._params["depth"] == "top"

    # 2. follow(full_card, depth="top") trims deep Betfair ladders so card never mixes full & top!
    full_raw = json.loads(_racing_snapshot_json())
    full_raw["stream"]["depth"] = "full"
    full_raw["odds"][2]["exchange"] = {
        "selectionId": 12345,
        "status": "active",
        "back": [[3.35, 100.0], [3.3, 250.0], [3.25, 400.0]],
        "lay": [[3.4, 50.0], [3.45, 120.0]],
        "traded": [[3.35, 1200.0], [3.4, 800.0]],
        "sp": {
            "actual": 3.4,
            "near": 3.38,
            "far": 3.36,
            "back": [[3.35, 50.0]],
            "lay": [[3.45, 75.0]],
        },
        "last": 3.35,
        "matched": 5400.5,
    }
    full_card = msgspec.json.decode(msgspec.json.encode(full_raw), type=EventSnapshot)
    with Betwatch(api_key="test_key", base_url="http://localhost:8888") as client:
        # Preserving full depth keeps full ladders intact.
        full_stream = client.follow(full_card)
        assert full_stream._params["depth"] == "full"
        assert full_card.odds[2].exchange is not None
        assert len(full_card.odds[2].exchange.back) == 3
        assert len(full_card.odds[2].exchange.traded) == 2

        # Explicit depth="top" trims held deep ladders to top-of-book!
        top_stream = client.follow(full_card, depth="top")
        assert top_stream._params["depth"] == "top"
        ex = full_card.odds[2].exchange
        assert ex is not None
        assert ex.back == [(3.35, 100.0)]
        assert ex.lay == [(3.4, 50.0)]
        assert ex.traded == []
        assert ex.sp is not None
        assert ex.sp.actual == 3.4 and ex.sp.near == 3.38 and ex.sp.far == 3.36
        assert ex.sp.back == [] and ex.sp.lay == []

    # 3. ScopeSnapshot.merge() merges subsequent pages so EventFrames for page 2+ apply cleanly!
    p1_raw = json.loads(_racing_snapshot_json())
    p1 = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": {"cursor": "cur_day", "sport": ["thoroughbred"]},
                "events": [p1_raw["event"]],
                "entrants": p1_raw["entrants"],
                "markets": p1_raw["markets"],
                "odds": p1_raw["odds"],
                "coverage": p1_raw["coverage"],
                "next": "page_2",
            }
        ),
        type=ScopeSnapshot,
    )
    p2 = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": {"cursor": "cur_day", "sport": ["thoroughbred"]},
                "events": [
                    {
                        "id": "evt_2",
                        "sport": "thoroughbred",
                        "name": "Flemington R2",
                        "scheduledStartAt": "2026-12-24T04:35:00Z",
                        "status": "open",
                        "racing": {"raceNumber": 2},
                    }
                ],
                "entrants": [
                    {
                        "id": "ent_2",
                        "eventId": "evt_2",
                        "competitorId": "cmp_2",
                        "name": "Via Sistina",
                        "racing": {"number": 1},
                    }
                ],
                "markets": [
                    {"eventId": "evt_2", "market": "win", "kind": "win", "state": "unsettled"}
                ],
                "odds": [
                    {
                        "eventId": "evt_2",
                        "market": "win",
                        "entrantId": "ent_2",
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "open",
                        "price": 2.4,
                        "rev": "0000000000000001",
                    }
                ],
                "coverage": [],
                "next": None,
            }
        ),
        type=ScopeSnapshot,
    )
    with Betwatch(api_key="test_key", base_url="http://localhost:8888") as client:
        client.follow(p1)
    p1.merge(p2)
    assert p1.next is None
    assert {e.id for e in p1.events} == {"evt_1", "evt_2"}
    assert len(p1.quotes("evt_2", "ent_2")) == 1
    # EventFrame for page-2 race applies cleanly and folds page-2 quotes!
    assert (
        p1.apply(
            frame_for_event(
                "event", "c_p2", msgspec.json.encode({"id": "evt_2", "status": "in_progress"})
            )
        )
        is True
    )
    assert p1.quotes("evt_2", "ent_2") == []


def test_coverage_upsert_preserves_book_and_exchange_symmetrically() -> None:
    raw = json.loads(_racing_snapshot_json())
    raw["coverage"][1]["book"] = {
        "active": 8,
        "priced": 8,
        "full": True,
        "fullAt": "2026-12-24T01:00:00Z",
        "firstFull": [
            {
                "entrantId": "ent_1",
                "price": 3.35,
                "observedAt": "2026-12-24T01:00:00Z",
            }
        ],
    }
    card = msgspec.json.decode(msgspec.json.encode(raw), type=EventSnapshot)

    # 1. Live Betfair runner-tick CoverageFrame carries updated exchange.matched with
    #    book=None and rev=None: MUST update exchange.matched AND preserve book (8/8,
    #    full=True, first_full) AND preserve existing rev fence against stale book frames!
    runner_tick_cov = frame_for_event(
        "coverage",
        "c_bf1",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "open",
                "exchange": {
                    "marketId": "1.234567890",
                    "status": "open",
                    "inPlay": True,
                    "currency": "GBP",
                    "matched": 512000.75,
                },
            }
        ),
    )
    assert card.apply(runner_tick_cov) is True
    bf_cov = next(c for c in card.coverage if c.source_id == "betfair")
    assert bf_cov.exchange is not None
    assert bf_cov.exchange.matched == 512000.75
    assert bf_cov.exchange.in_play is True
    assert bf_cov.book is not None
    assert bf_cov.book.active == 8 and bf_cov.book.priced == 8 and bf_cov.book.full is True
    assert bf_cov.book.first_full is not None and bf_cov.book.first_full[0].price == 3.35
    assert bf_cov.rev == "0000000000000020.00000001"

    # Stale older book frame MUST STILL be fenced out after the rev-less runner tick!
    stale_book_cov = frame_for_event(
        "coverage",
        "c_bf_stale",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "open",
                "book": {"active": 9, "priced": 5, "full": False},
                "rev": "0000000000000019.00000001",
            }
        ),
    )
    assert card.apply(stale_book_cov) is False
    bf_cov = next(c for c in card.coverage if c.source_id == "betfair")
    assert bf_cov.book is not None and bf_cov.book.active == 8

    # 2. Subsequent book-only CoverageFrame omits exchange and firstFull:
    #    MUST update book counts AND preserve both first_full and exchange!
    book_only_cov = frame_for_event(
        "coverage",
        "c_bf2",
        msgspec.json.encode(
            {
                "eventId": "evt_1",
                "market": "win",
                "sourceId": "betfair",
                "status": "open",
                "book": {
                    "active": 7,
                    "priced": 7,
                    "full": True,
                    "fullAt": "2026-12-24T01:00:00Z",
                },
                "rev": "0000000000000021.0000000000000003",
            }
        ),
    )
    assert card.apply(book_only_cov) is True
    bf_cov = next(c for c in card.coverage if c.source_id == "betfair")
    assert bf_cov.book is not None
    assert bf_cov.book.active == 7 and bf_cov.book.priced == 7 and bf_cov.book.full is True
    assert bf_cov.book.first_full is not None and bf_cov.book.first_full[0].price == 3.35
    assert bf_cov.exchange is not None and bf_cov.exchange.matched == 512000.75


def test_trading_lookup_helpers_and_odds_spread_and_scope_to_records() -> None:
    raw = json.loads(_racing_snapshot_json())
    raw["entrants"].append(
        {
            "id": "ent_2",
            "eventId": "evt_1",
            "competitorId": "cmp_2",
            "name": "Mr Brightside",
            "racing": {"number": 2, "barrier": 2},
        }
    )
    raw["entrants"].append(
        {
            "id": "ent_3",
            "eventId": "evt_1",
            "competitorId": "cmp_3",
            "name": "Scratched Runner",
            "scratched": True,
            "racing": {"number": 3},
        }
    )
    raw["odds"].append(
        {
            "eventId": "evt_1",
            "market": "win",
            "entrantId": "ent_2",
            "sourceId": "sportsbet",
            "kind": "fixed",
            "status": "open",
            "price": 2.0,
            "rev": "0000000000000020",
        }
    )
    raw["odds"].append(
        {
            "eventId": "evt_1",
            "market": "win",
            "entrantId": "ent_2",
            "sourceId": "betfair",
            "kind": "exchange",
            "status": "open",
            "exchange": {
                "selectionId": 12346,
                "status": "active",
                "back": [[2.04, 200.0]],
                "lay": [[2.08, 150.0]],
                "last": 2.04,
            },
            "rev": "0000000000000020",
        }
    )

    card = msgspec.json.decode(msgspec.json.encode(raw), type=EventSnapshot)
    assert [e.id for e in card.active_entrants()] == ["ent_1", "ent_2"]
    ent1 = card.entrant_for("ent_1")
    assert ent1 is not None and ent1.name == "Pride Of Jenni"
    assert card.entrant_for("missing") is None
    place_mkt = card.market_for("place")
    assert place_mkt is not None and place_mkt.places_paid == 3
    assert card.coverage_for("williamhill") is not None
    bf_mkt = card.exchange_market()
    assert bf_mkt is not None and bf_mkt.currency == "GBP" and bf_mkt.market_id == "1.234567890"
    assert card.best_lay("ent_1") == 3.4
    assert card.prices_by_source("ent_1") == {"sportsbet": 3.2, "betfair": 3.35}
    bf_quote = next(q for q in card.odds if q.source_id == "betfair" and q.entrant_id == "ent_1")
    assert bf_quote.spread is not None and math.isclose(bf_quote.spread, 0.05, abs_tol=1e-9)
    sb_quote = next(q for q in card.odds if q.source_id == "sportsbet" and q.entrant_id == "ent_1")
    assert sb_quote.spread is None

    # Book overround (sportsbet: 1/3.2 + 1/2.0 - 1) vs best-of-market (1/3.35 + 1/2.04 - 1)
    sb_or = card.market_overround(source="sportsbet")
    best_or = card.market_overround()
    assert sb_or is not None and math.isclose(sb_or, 1 / 3.2 + 1 / 2.0 - 1.0, rel_tol=1e-9)
    assert best_or is not None and math.isclose(best_or, 1 / 3.35 + 1 / 2.04 - 1.0, rel_tol=1e-9)
    assert best_or < sb_or

    # Same helpers + denormalized to_records() on ScopeSnapshot
    snap = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": raw["stream"],
                "events": [raw["event"]],
                "entrants": raw["entrants"],
                "markets": raw["markets"],
                "odds": raw["odds"],
                "coverage": raw["coverage"],
            }
        ),
        type=ScopeSnapshot,
    )
    assert snap.event_for("evt_1") is not None
    assert [e.id for e in snap.active_entrants("evt_1")] == ["ent_1", "ent_2"]
    assert snap.entrant_for("ent_2") is not None
    assert snap.market_for("evt_1", "win") is not None
    assert snap.coverage_for("evt_1", "betfair") is not None
    assert snap.exchange_market("evt_1") is not None
    assert snap.best_price("evt_1", "ent_1") == 3.35
    assert snap.lowest_price("evt_1", "ent_1") == 3.2
    assert snap.best_lay("evt_1", "ent_1") == 3.4
    assert snap.price("evt_1", "ent_1", "sportsbet") == 3.2
    assert snap.prices_by_source("evt_1", "ent_1") == {"sportsbet": 3.2, "betfair": 3.35}
    scope_or = snap.market_overround("evt_1", source="sportsbet")
    assert scope_or is not None and math.isclose(scope_or, sb_or, rel_tol=1e-9)

    records = snap.to_records()
    assert len(records) == len(snap.odds)
    assert all(r["eventName"] == "Flemington R1" for r in records)
    assert all(r["scheduledStartAt"] == "2026-12-24T04:00:00Z" for r in records)
    assert any(r["entrantName"] == "Mr Brightside" for r in records)


def test_scope_snapshot_indexed_quotes_and_event_folding_equivalence() -> None:
    events = []
    entrants = []
    odds = []
    for r in range(20):
        eid = f"evt_{r}"
        events.append(
            {
                "id": eid,
                "sport": "thoroughbred",
                "name": f"Race {r}",
                "scheduledStartAt": "2026-12-25T04:00:00Z",
                "status": "open",
                "racing": {"raceNumber": r + 1},
            }
        )
        for e in range(4):
            ent_id = f"ent_{r}_{e}"
            entrants.append(
                {
                    "id": ent_id,
                    "eventId": eid,
                    "competitorId": f"cmp_{r}_{e}",
                    "name": f"Runner {e}",
                    "racing": {"number": e + 1},
                }
            )
            for mkt in ("win", "place"):
                odds.append(
                    {
                        "eventId": eid,
                        "market": mkt,
                        "entrantId": ent_id,
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "open",
                        "price": 3.0 + e,
                        "rev": "0000000000000001",
                    }
                )
    snap = msgspec.json.decode(
        msgspec.json.encode(
            {
                "stream": {"cursor": "cur_1"},
                "events": events,
                "entrants": entrants,
                "markets": [],
                "odds": odds,
                "coverage": [],
            }
        ),
        type=ScopeSnapshot,
    )
    # Indexed event-level quotes match full scan across markets and after withdrawals/sorts.
    assert len(snap.quotes("evt_5", market="win")) == 4
    assert len(snap.quotes("evt_5", market="place")) == 4

    # Withdraw one row and re-sort underlying list in place.
    assert (
        snap.apply(
            frame_for_event(
                "odds",
                "c_w",
                msgspec.json.encode(
                    {
                        "eventId": "evt_5",
                        "market": "win",
                        "entrantId": "ent_5_0",
                        "sourceId": "sportsbet",
                        "kind": "fixed",
                        "status": "withdrawn",
                        "rev": "0000000000000002",
                    }
                ),
            )
        )
        is True
    )
    snap.odds.sort(key=lambda q: q.natural_key, reverse=True)
    assert len(snap.quotes("evt_5", market="win")) == 3

    # Status-unchanged EventFrame updates updatedAt without folding; status transition folds only evt_5!
    assert (
        snap.apply(
            frame_for_event(
                "event",
                "c_u",
                msgspec.json.encode(
                    {
                        "id": "evt_5",
                        "status": "open",
                        "updatedAt": "2026-12-25T04:01:00Z",
                    }
                ),
            )
        )
        is True
    )
    assert len(snap.quotes("evt_5", market="win")) == 3
    assert (
        snap.apply(
            frame_for_event(
                "event",
                "c_f",
                msgspec.json.encode(
                    {
                        "id": "evt_5",
                        "status": "final",
                        "updatedAt": "2026-12-25T04:05:00Z",
                    }
                ),
            )
        )
        is True
    )
    assert snap.quotes("evt_5", market="win") == []
    assert snap.quotes("evt_5", market="place") == []
    assert len(snap.quotes("evt_6", market="win")) == 4


def test_snapshot_all_and_watch_scope_sync_and_resync(monkeypatch: pytest.MonkeyPatch) -> None:
    from betwatch import EventFrame

    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    snap_calls: list[dict[str, str]] = []
    stream_calls = 0

    def page_body(cursor: str, event_id: str, next_cursor: str | None = None) -> dict[str, object]:
        return {
            "stream": {"cursor": cursor, "sport": ["thoroughbred"]},
            "events": [
                {
                    "id": event_id,
                    "sport": "thoroughbred",
                    "name": f"Race {event_id}",
                    "scheduledStartAt": "2026-12-25T04:00:00Z",
                    "status": "open",
                }
            ],
            "entrants": [],
            "markets": [],
            "odds": [],
            "coverage": [],
            "next": next_cursor,
        }

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal stream_calls
        if request.url.path == "/v2/events/snapshot":
            params = dict(request.url.params)
            snap_calls.append(params)
            if params.get("after") == "pg_2":
                return httpx.Response(200, json=page_body("cur_1", "evt_2", None))
            if params.get("resyncToken") == "rst_scope":
                return httpx.Response(200, json=page_body("cur_2", "evt_3", None))
            return httpx.Response(200, json=page_body("cur_1", "evt_1", "pg_2"))
        assert request.url.path == "/v2/stream"
        stream_calls += 1
        if stream_calls == 1:
            return httpx.Response(
                200,
                content=(
                    b'id: cur_1\nevent: ready\ndata: {"cursor":"cur_1"}\n\n'
                    b'id: cur_r\nevent: resync\ndata: {"reason":"entity_merged","resyncToken":"rst_scope"}\n\n'
                ),
                headers={"content-type": "text/event-stream"},
            )
        return httpx.Response(
            200,
            content=(
                b'id: cur_2\nevent: ready\ndata: {"cursor":"cur_2"}\n\n'
                b'id: cur_3\nevent: event\ndata: {"id":"evt_3","status":"in_progress"}\n\n'
            ),
            headers={"content-type": "text/event-stream"},
        )

    resynced: list[list[str]] = []
    with Betwatch(
        api_key="test_key",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        with client.watch_scope(
            RacingScope(sport="thoroughbred"),
            reconnect=True,
            on_resync=lambda s: resynced.append([e.id for e in s.events]),
        ) as live:
            assert [e.id for e in live.snapshot.events] == ["evt_1", "evt_2"]
            for frame in live:
                if isinstance(frame, EventFrame):
                    live.snapshot.apply(frame)
                    break
            ev3 = live.snapshot.event_for("evt_3")
            assert ev3 is not None and ev3.status == "in_progress"

    assert resynced == [["evt_3"]]
    assert any(p.get("after") == "pg_2" for p in snap_calls)
    assert any(p.get("resyncToken") == "rst_scope" for p in snap_calls)


async def test_snapshot_all_and_watch_scope_async() -> None:
    from betwatch import EventFrame

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/v2/events/snapshot":
            if request.url.params.get("after") == "pg_2":
                return httpx.Response(
                    200,
                    json={
                        "stream": {"cursor": "cur_a1", "sport": ["thoroughbred"]},
                        "events": [
                            {
                                "id": "evt_2",
                                "sport": "thoroughbred",
                                "name": "R2",
                                "scheduledStartAt": "2026-12-25T04:30:00Z",
                                "status": "open",
                            }
                        ],
                        "entrants": [],
                        "markets": [],
                        "odds": [],
                        "coverage": [],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "stream": {"cursor": "cur_a1", "sport": ["thoroughbred"]},
                    "events": [
                        {
                            "id": "evt_1",
                            "sport": "thoroughbred",
                            "name": "R1",
                            "scheduledStartAt": "2026-12-25T04:00:00Z",
                            "status": "open",
                        }
                    ],
                    "entrants": [],
                    "markets": [],
                    "odds": [],
                    "coverage": [],
                    "next": "pg_2",
                },
            )
        return httpx.Response(
            200,
            content=(
                b'id: cur_a1\nevent: ready\ndata: {"cursor":"cur_a1"}\n\n'
                b'id: cur_a2\nevent: event\ndata: {"id":"evt_2","status":"closed"}\n\n'
            ),
            headers={"content-type": "text/event-stream"},
        )

    async with AsyncBetwatch(
        api_key="test_key",
        base_url="http://localhost:8888",
        transport=httpx.MockTransport(handler),
    ) as client:
        async with client.watch_scope(RacingScope(sport="thoroughbred"), reconnect=False) as live:
            assert [e.id for e in live.snapshot.events] == ["evt_1", "evt_2"]
            async for frame in live:
                if isinstance(frame, EventFrame):
                    assert live.snapshot.apply(frame) is True
                    break
            ev2 = live.snapshot.event_for("evt_2")
            assert ev2 is not None and ev2.status == "closed"
