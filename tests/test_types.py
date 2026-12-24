from __future__ import annotations

from datetime import UTC, datetime

import msgspec

from betwatch import Event, EventSnapshot, EventSummary, to_dict, to_json, to_records
from betwatch.types.event import EventPage


def test_event_round_trips_camel_json_and_dumps_for_pandas() -> None:
    raw = (
        b'{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z",'
        b'"status":"open","venueId":"ven_1","meetingId":"mtg_1","racing":{"raceNumber":1},'
        b'"links":[{"sourceId":"palmerbet","nativeIds":["uuid"]}],'
        b'"updatedAt":"2026-08-14T03:00:00Z"}'
    )
    event = msgspec.json.decode(raw, type=Event)
    assert event.id == "evt_1"
    assert event.scheduled_start_at == datetime(2026, 8, 14, 4, 0, tzinfo=UTC)
    assert event.racing is not None and event.racing.race_number == 1
    assert event.links[0].native_ids == ["uuid"] and event.links[0].url is None
    dumped = event.to_dict()
    assert dumped["id"] == "evt_1"
    assert dumped["venueId"] == "ven_1"
    records = to_records([event])
    assert records[0]["id"] == "evt_1"
    assert b'"evt_1"' in to_json(event)
    assert to_dict(event)["name"] == "R1"


def test_snapshot_and_page_decode_nested_collections() -> None:
    raw = (
        b'{"stream":{"cursor":"cur_1","event":["evt_1"],"source":[]},'
        b'"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open","racing":{"raceNumber":1}},'
        b'"entrants":[{"id":"ent_1","eventId":"evt_1","competitorId":"cmp_1","name":"A",'
        b'"entryState":"listed","racing":{"number":1}}],'
        b'"markets":[{"eventId":"evt_1","market":"win","kind":"win","state":"unsettled"}],'
        b'"odds":[],"coverage":[]}'
    )
    card = msgspec.json.decode(raw, type=EventSnapshot)
    assert card.stream.cursor == "cur_1"
    assert card.event.id == "evt_1"
    assert card.entrants[0].competitor_id == "cmp_1"
    assert card.entrants[0].racing.number == 1
    assert card.markets[0].market == "win"
    assert to_records(card.entrants)[0]["eventId"] == "evt_1"

    page = msgspec.json.decode(
        b'{"items":[{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open","racing":{}}],"next":"lst_2"}',
        type=EventPage,
    )
    assert len(page) == 1
    assert page[0].id == "evt_1"
    assert [item.id for item in page] == ["evt_1"]
    assert page.next == "lst_2"
    assert page[0].is_open
    assert page.next_open is page[0]
    from betwatch import EventStatuses

    assert page[0].status == EventStatuses.OPEN
    assert page[0].status != EventStatuses.FINAL


def test_unknown_status_is_rejected_at_decode() -> None:
    import pytest

    with pytest.raises(msgspec.ValidationError):
        msgspec.json.decode(
            b'{"id":"evt_1","sport":"thoroughbred","name":"R1",'
            b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"resulted","racing":{}}',
            type=Event,
        )


def test_pyright_rejects_impossible_status_eq() -> None:
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    ok = subprocess.run(
        ["uv", "run", "pyright", "tests/typing/status_eq_ok.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = subprocess.run(
        ["uv", "run", "pyright", "tests/typing/status_eq_bad.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode != 0, "pyright must reject event.status == 'resulted'"
    combined = bad.stdout + bad.stderr
    assert "resulted" in combined.lower() or "overlap" in combined.lower()


def test_ty_rejects_impossible_status_compare() -> None:
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    ok = subprocess.run(
        ["uv", "run", "ty", "check", "tests/typing/status_ok.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = subprocess.run(
        ["uv", "run", "ty", "check", "tests/typing/status_bad.py"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode != 0, "ty must reject event.status == 'resulted'"
    combined = bad.stdout + bad.stderr
    assert (
        "resulted" in combined.lower()
        or "literal" in combined.lower()
        or "invalid" in combined.lower()
    )


def test_scope_filters_are_strict_on_requests() -> None:
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for checker in (["uv", "run", "pyright"], ["uv", "run", "ty", "check"]):
        ok = subprocess.run(
            [*checker, "tests/typing/scope_ok.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        assert ok.returncode == 0, ok.stdout + ok.stderr
        bad = subprocess.run(
            [*checker, "tests/typing/scope_bad.py"],
            cwd=root,
            capture_output=True,
            text=True,
            check=False,
        )
        assert bad.returncode != 0, "request filters must reject response-only unknown values"


def test_empty_collections_decode_as_empty_lists() -> None:
    from betwatch._base_client import decode_model

    raw = (
        b'{"stream":{"cursor":"cur_1","event":["evt_1"],"source":[]},'
        b'"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open","racing":{}},'
        b'"entrants":[],"markets":[],"odds":[],"coverage":[]}'
    )
    card = decode_model("/v2/events/evt_1/snapshot", raw, EventSnapshot)
    assert card.entrants == []
    assert card.markets == []
    assert card.odds == []


def test_snapshot_price_helpers() -> None:
    card = msgspec.json.decode(
        b'{"stream":{"cursor":"cur_1","event":["evt_1"],"source":[]},'
        b'"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open","racing":{}},'
        b'"entrants":[{"id":"ent_1","eventId":"evt_1","competitorId":"cmp_1","name":"A",'
        b'"entryState":"listed","racing":{"number":4}}],'
        b'"markets":[],'
        b'"odds":[{"eventId":"evt_1","market":"win",'
        b'"sourceId":"sportsbet","kind":"fixed",'
        b'"state":"available","confirmation":"confirmed","price":3.2,"entrantId":"ent_1"},'
        b'{"eventId":"evt_1","market":"win",'
        b'"sourceId":"tab","kind":"fixed",'
        b'"state":"available","confirmation":"confirmed","price":2.8,"entrantId":"ent_1"}],'
        b'"coverage":[]}',
        type=EventSnapshot,
    )
    runner = card.entrants[0]
    assert runner.number == 4
    assert card.best_price(runner) == 3.2
    assert card.lowest_price(runner) == 2.8
    assert card.price(runner, "sportsbet") == 3.2
    assert len(card.quotes(runner)) == 2


def test_racing_and_exchange_fields_decode_v211_r2() -> None:
    """Scratching, gear, enrichment, and tuple-ladder Betfair fields decode cleanly."""
    from betwatch._base_client import decode_model
    from betwatch.types.entrant import Entrant
    from betwatch.types.odds import Odds

    entrant = decode_model(
        "/v2/entrants/ent_1",
        b'{"id":"ent_1","eventId":"evt_1","competitorId":"cmp_1","name":"A",'
        b'"entryState":"listed","scratched":true,"racing":{"number":3,"emergency":true,'
        b'"blinkers":true,"gear":"Blinkers first time","riderClaimKg":1.5,'
        b'"scratchedAt":"2026-08-14T03:00:00Z",'
        b'"deduction":{"kind":"range","winMin":5,"winMax":8}},'
        b'"enrichment":{"form":"12x3","sex":"gelding","colour":"bay",'
        b'"sire":{"name":"I Am Invincible"}}}',
        Entrant,
    )
    racing = entrant.racing
    assert racing.emergency is True and racing.blinkers is True
    assert racing.rider_claim_kg == 1.5
    assert racing.scratched_at == datetime(2026, 8, 14, 3, 0, tzinfo=UTC)
    assert racing.deduction is not None
    assert (racing.deduction.kind, racing.deduction.win_min, racing.deduction.win_max) == (
        "range",
        5,
        8,
    )
    assert racing.deduction.win_cents is None
    assert entrant.enrichment is not None
    assert entrant.enrichment.form == "12x3"
    assert entrant.enrichment.sire is not None and entrant.enrichment.sire.name == "I Am Invincible"

    newer = decode_model(
        "/v2/entrants/ent_1",
        b'{"id":"ent_1","eventId":"evt_1","competitorId":"cmp_1","name":"A",'
        b'"entryState":"listed","racing":{"deduction":{"kind":"provisional"}}}',
        Entrant,
    )
    assert newer.racing.deduction is not None and newer.racing.deduction.kind == "unknown"

    odds = decode_model(
        "/v2/odds",
        b'{"eventId":"evt_1","market":"win","entrantId":"ent_1",'
        b'"sourceId":"betfair","kind":"exchange","state":"available","confirmation":"confirmed",'
        b'"exchange":{"selectionId":5678,"status":"active",'
        b'"back":[[3.1,120.5],[3.05,50]],"lay":[[3.15,40.0]],"last":3.1,"matched":1234.5,'
        b'"sp":{"near":3.2,"far":3.0}},"rev":"0000000000000010"}',
        Odds,
    )
    assert odds.exchange is not None
    assert odds.exchange.selection_id == 5678
    assert odds.exchange.back == [(3.1, 120.5), (3.05, 50.0)]
    assert odds.best_back == 3.1
    assert odds.best_back_size == 120.5
    assert odds.best_lay == 3.15
    assert odds.best_lay_size == 40.0
    assert odds.last_traded == 3.1
    assert odds.exchange.matched == 1234.5
    assert odds.exchange.sp is not None and odds.exchange.sp.near == 3.2
    assert odds.natural_key == ("evt_1", "win", "ent_1", "betfair")


def test_settled_place_exchange_preserves_each_history_and_volume_changes() -> None:
    from betwatch import ChangeTracker, Odds
    from betwatch._base_client import decode_model

    raw = (
        b'{"eventId":"evt_1","market":"place","entrantId":"ent_1","state":"settled",'
        b'"sourceId":"betfair","kind":"exchange",'
        b'"exchange":{"status":"winner","sp":{"actual":2.32},"matched":12.34,'
        b'"backHistory":[{"price":2.3,"updatedAt":"2026-12-14T01:00:00Z"}],'
        b'"layHistory":[{"price":2.4,"updatedAt":"2026-12-14T01:00:00Z"}],'
        b'"lastHistory":[{"price":0,"updatedAt":"2026-12-14T01:00:00Z"}]}}'
    )
    row = decode_model("/v2/odds", raw, Odds)
    exchange = row.exchange
    assert exchange is not None
    assert exchange.sp is not None and exchange.sp.actual == 2.32
    assert exchange.matched == 12.34
    assert exchange.back_history[0].price == 2.3
    assert exchange.lay_history[0].price == 2.4
    assert exchange.last_history[0].price == 0
    tracker = ChangeTracker()
    assert tracker.changed(row)
    assert not tracker.changed(decode_model("/v2/odds", raw, Odds))
    assert tracker.changed(decode_model("/v2/odds", raw.replace(b"12.34", b"12.35"), Odds))


def test_event_snapshot_apply_upserts_live_frames() -> None:
    from betwatch.types.stream import frame_for_event

    def odds(source_id: str, price: float, event: str = "evt_1") -> bytes:
        return msgspec.json.encode(
            {
                "eventId": event,
                "market": "win",
                "entrantId": "ent_1",
                "sourceId": source_id,
                "kind": "fixed",
                "state": "available",
                "confirmation": "confirmed",
                "price": price,
            }
        )

    card = msgspec.json.decode(
        b'{"stream":{"cursor":"c"},"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open","racing":{"raceNumber":1}},'
        b'"entrants":[{"id":"ent_1","eventId":"evt_1","competitorId":"c","name":"A",'
        b'"entryState":"listed"}],"markets":[],"odds":['
        + odds("sb", 3.0)
        + b","
        + odds("tab", 2.5)
        + b"]}",
        type=EventSnapshot,
    )
    assert card.apply(frame_for_event("odds", "c1", odds("tab", 4.0))) is True
    assert card.apply(frame_for_event("odds", "c2", odds("tab", 4.0))) is False, "republish"
    assert card.apply(frame_for_event("odds", "c3", odds("bf", 5.0))) is True
    assert card.apply(frame_for_event("odds", "c4", odds("x", 9.0, event="evt_2"))) is False
    assert [(q.source_id, q.price) for q in card.odds] == [("sb", 3.0), ("tab", 4.0), ("bf", 5.0)]
    assert card.best_price("ent_1") == 5.0

    card.odds.pop(0)  # edited behind apply's back: the index must not go stale
    assert card.apply(frame_for_event("odds", "c5", odds("bf", 6.0))) is True
    assert [(q.source_id, q.price) for q in card.odds] == [("tab", 4.0), ("bf", 6.0)]

    closed = msgspec.json.encode({"id": "evt_1", "status": "closed"})
    assert card.apply(frame_for_event("event", "c6", closed)) is True
    assert card.event.status == "closed" and card.event.name == "R1"
    # Closed event immediately folds held quotes to suspended and moves price -> last_price.
    assert all(q.state == "suspended" and q.price is None for q in card.odds)
    assert card.best_price("ent_1") is None
    assert b'"odds"' in card.to_json() and b"__dict__" not in card.to_json()


def test_book_coverage_and_stream_url_decode() -> None:
    """Coverage books, exchange market fields, and follow URL arrive typed on REST and SSE."""
    from betwatch import ChangeTracker, CoverageBookStatuses, ScopeSnapshot
    from betwatch._base_client import decode_model
    from betwatch.types.stream import CoverageFrame, frame_for_event

    def coverage(status: str, priced: int, *, full: bool = False, rev: str | None = None) -> bytes:
        book: dict[str, object] = {"status": status, "active": 2, "priced": priced}
        if full:
            book["fullAt"] = "2026-10-30T01:00:00Z"
            book["firstFull"] = [
                {"entrantId": "ent_1", "price": 2.4, "observedAt": "2026-10-30T00:59:58Z"},
                {"entrantId": "ent_2", "price": 5.5, "observedAt": "2026-10-30T01:00:00Z"},
            ]
        payload: dict[str, object] = {
            "eventId": "evt_1",
            "market": "win",
            "sourceId": "sportsbet",
            "state": "priced",
            "observedAt": "2026-10-30T01:00:00Z",
            "book": book,
        }
        if rev is not None:
            payload["rev"] = rev
        return msgspec.json.encode(payload)

    snap = decode_model(
        "/v2/events/snapshot",
        b'{"stream":{"cursor":"cur_1","event":[],"source":["sportsbet"],"sport":["greyhound"],'
        b'"url":"/v2/stream?cursor=cur_1&snapshot=none&source=sportsbet&sport=greyhound"},'
        b'"events":[],"entrants":[],"markets":[],"odds":[{"eventId":"evt_1","market":"win",'
        b'"entrantId":"ent_1","sourceId":"sportsbet","kind":"fixed",'
        b'"state":"available","confirmation":"confirmed","price":2.6}],'
        b'"coverage":[' + coverage("full", 2, full=True) + b"]}",
        ScopeSnapshot,
    )
    assert (
        snap.stream.url == "/v2/stream?cursor=cur_1&snapshot=none&source=sportsbet&sport=greyhound"
    )
    book = snap.coverage[0].book
    assert book is not None and book.status == CoverageBookStatuses.FULL
    assert (book.active, book.priced) == (2, 2)
    assert book.full_at == datetime(2026, 10, 30, 1, 0, tzinfo=UTC)
    assert book.first_full is not None
    assert [(p.entrant_id, p.price) for p in book.first_full] == [("ent_1", 2.4), ("ent_2", 5.5)]
    assert to_records(snap.coverage)[0]["book"]["firstFull"][1]["entrantId"] == "ent_2"

    # Book is optional, and a status newer than the SDK reads as "unknown".
    bare = frame_for_event(
        "coverage", "c0", coverage("partial", 1).replace(b',"book":{', b',"x":{')
    )
    assert isinstance(bare, CoverageFrame) and bare.data.book is None
    newer = frame_for_event("coverage", "c0", coverage("overpriced", 1))
    assert isinstance(newer, CoverageFrame) and newer.data.book is not None
    assert newer.data.book.status == "unknown"

    # A book that moves is a change even when state does not.
    tracker = ChangeTracker()
    assert tracker.changed(frame_for_event("coverage", "c1", coverage("partial", 1))) is True
    assert tracker.changed(frame_for_event("coverage", "c2", coverage("partial", 1))) is False
    assert tracker.changed(frame_for_event("coverage", "c3", coverage("full", 2, full=True)))

    card = msgspec.json.decode(
        b'{"stream":{"cursor":"c"},"event":{"id":"evt_1","sport":"greyhound","name":"R1",'
        b'"scheduledStartAt":"2026-10-30T04:00:00Z","status":"open"},"coverage":['
        + coverage("partial", 1, rev="0000000000000001.00000001")
        + b"]}",
        type=EventSnapshot,
    )
    assert (
        card.apply(
            frame_for_event(
                "coverage", "c4", coverage("partial", 1, rev="0000000000000001.00000001")
            )
        )
        is False
    )
    assert (
        card.apply(
            frame_for_event(
                "coverage", "c5", coverage("full", 2, full=True, rev="0000000000000002.00000002")
            )
        )
        is True
    )
    assert card.coverage[0].book is not None and card.coverage[0].book.status == "full"


def test_current_price_helpers_exclude_unconfirmed_and_unavailable_quotes() -> None:
    event = Event(
        id="evt_1",
        sport="harness",
        name="R10",
        scheduled_start_at=datetime.now(UTC),
        status="open",
    )
    rows: list[dict[str, object]] = [
        {"sourceId": "fresh", "price": 4, "state": "available", "confirmation": "confirmed"},
        {
            "sourceId": "unconfirmed",
            "lastPrice": 21,
            "state": "unknown",
            "confirmation": "unconfirmed",
        },
        {
            "sourceId": "suspended",
            "lastPrice": 16,
            "state": "suspended",
            "confirmation": "confirmed",
        },
        {"sourceId": "legacy", "price": 3, "state": "available"},
    ]
    for row in rows:
        row.update(eventId="evt_1", entrantId="ent_1", market="win", kind="fixed")
    card = msgspec.json.decode(
        msgspec.json.encode({"stream": {"cursor": "cur_1"}, "event": event, "odds": rows}),
        type=EventSnapshot,
    )
    assert card.best_price("ent_1") == 4
    assert card.lowest_price("ent_1") == 3
    assert card.price("ent_1", "unconfirmed") is None
    assert [quote.source_id for quote in card.quotes("ent_1")] == ["fresh", "legacy"]


def test_event_summary_and_form_preserve_unknown_facts() -> None:
    from betwatch import CompetitorForm

    body = {
        "event": {
            "id": "evt_1",
            "sport": "harness",
            "name": "R10",
            "scheduledStartAt": "2026-10-30T11:37:00Z",
            "status": "open",
        },
        "markets": [{"eventId": "evt_1", "market": "win", "kind": "win", "state": "unsettled"}],
        "maxAge": 120,
        "summary": [
            {
                "entrantId": "ent_1",
                "name": "Chillax",
                "number": 3,
                "prices": [
                    {
                        "market": "win",
                        "kind": "fixed",
                        "best": 4,
                        "bestSourceIds": ["sportsbet", "tab"],
                        "median": 3.5,
                        "sourceCount": 2,
                        "latestCheckedAt": "2026-10-30T11:35:58Z",
                        "oldestCheckedAt": "2026-10-30T11:35:00Z",
                    }
                ],
            }
        ],
    }
    summary = msgspec.json.decode(msgspec.json.encode(body), type=EventSummary)
    assert summary.max_age == 120
    assert summary.summary[0].prices[0].median == 3.5
    assert summary.summary[0].prices[0].best_source_ids == ["sportsbet", "tab"]

    form = msgspec.json.decode(
        b'{"items":[{"eventId":"evt_1","entrantId":"ent_1",'
        b'"scheduledStartAt":"2026-10-29T11:00:00Z",'
        b'"raceNumber":9,"number":3,"finish":null,"fieldSize":8,"distanceMeters":null,'
        b'"startingPrice":null,"winningMargin":null}]}',
        type=CompetitorForm,
    )
    assert form[0].finish is None and form[0].distance_meters is None
    assert form[0].field_size == 8 and form[0].starting_price is None


def test_source_region_brand_currency_and_pricing_group() -> None:
    from betwatch.types.source import SourcePage

    raw = (
        b'{"items":['
        b'{"id":"ladbrokes","brand":"ladbrokes","name":"Ladbrokes","kind":"bookmaker",'
        b'"region":"au","currency":"AUD","pricingGroup":"entain","capabilities":["fixed"]},'
        b'{"id":"ladbrokes-gb","brand":"ladbrokes","name":"Ladbrokes","kind":"bookmaker",'
        b'"region":"gb","currency":"GBP","capabilities":["fixed","each_way","bog"]},'
        b'{"id":"fanduel","brand":"fanduel","name":"FanDuel","kind":"bookmaker",'
        b'"region":"us","jurisdictions":["us-nj","us-ny"],"currency":"USD"},'
        b'{"id":"betfair","brand":"betfair","name":"Betfair","kind":"exchange"}]}'
    )
    page = msgspec.json.decode(raw, type=SourcePage)
    assert [s.region for s in page.items] == ["au", "gb", "us", None]
    assert page.items[0].pricing_group == "entain"
    assert page.items[1].capabilities == ["fixed", "each_way", "bog"]
    assert page.items[2].jurisdictions == ["us-nj", "us-ny"]


def test_event_snapshot_secondary_index_sort_and_withdrawn_tombstone() -> None:
    from betwatch.types.stream import frame_for_event

    def odds_bytes(
        source_id: str,
        price: float | None,
        *,
        entrant: str = "ent_1",
        market: str = "win",
        state: str = "available",
        rev: str | None = None,
    ) -> bytes:
        payload: dict[str, object] = {
            "eventId": "evt_1",
            "market": market,
            "entrantId": entrant,
            "sourceId": source_id,
            "kind": "fixed",
            "state": state,
            "confirmation": "confirmed",
            "price": price,
        }
        if rev is not None:
            payload["rev"] = rev
        return msgspec.json.encode(payload)

    card = msgspec.json.decode(
        b'{"stream":{"cursor":"c"},"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open"},'
        b'"entrants":[{"id":"ent_1","eventId":"evt_1","competitorId":"c1","name":"A","entryState":"listed"},'
        b'{"id":"ent_2","eventId":"evt_1","competitorId":"c2","name":"B","entryState":"listed"}],'
        b'"odds":['
        + odds_bytes("sb", 3.0, rev="0000000000000001")
        + b","
        + odds_bytes("tab", 4.5, rev="0000000000000001")
        + b","
        + odds_bytes("bf", 2.2, entrant="ent_2", rev="0000000000000001")
        + b"]}",
        type=EventSnapshot,
    )
    assert card.best_price("ent_1") == 4.5
    assert card.lowest_price("ent_1") == 3.0
    assert card.price("ent_1", "tab") == 4.5

    # In-place sort preserves length; secondary index must still resolve accurately.
    card.odds.sort(key=lambda q: q.source_id, reverse=True)
    assert card.best_price("ent_1") == 4.5
    assert card.lowest_price("ent_1") == 3.0
    assert card.price("ent_1", "sb") == 3.0
    assert card.price("ent_2", "bf") == 2.2

    # Withdrawn tombstone removes the row from card.odds and is idempotent on replay.
    assert (
        card.apply(
            frame_for_event(
                "odds", "c2", odds_bytes("sb", None, state="withdrawn", rev="0000000000000002")
            )
        )
        is True
    )
    assert (
        card.apply(
            frame_for_event(
                "odds", "c3", odds_bytes("sb", None, state="withdrawn", rev="0000000000000002")
            )
        )
        is False
    )
    # Stale replay frame older than the withdrawal tombstone is ignored (no zombie quote!).
    assert (
        card.apply(frame_for_event("odds", "c4", odds_bytes("sb", 3.5, rev="0000000000000001")))
        is False
    )
    assert card.price("ent_1", "sb") is None
    assert all(q.source_id != "sb" for q in card.odds)
    # Remaining quotes still resolve after swap-remove.
    assert card.best_price("ent_2") == 2.2
    assert card.price("ent_2", "bf") == 2.2


def test_event_snapshot_apply_stream_event_result_preserves_and_replaces() -> None:
    from betwatch.types.stream import frame_for_event

    card = msgspec.json.decode(
        b'{"stream":{"cursor":"c"},"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"interim",'
        b'"result":{"state":"provisional","completeness":"partial","fieldSize":8,'
        b'"positionsReported":1,"positions":[{"place":1,"entrantIds":["ent_1"],'
        b'"entrants":[{"id":"ent_1","number":1,"name":"A","startingPrice":3.2}]}]}}}',
        type=EventSnapshot,
    )
    # Status-only update without `result` preserves the existing result.
    status_only = msgspec.json.encode({"id": "evt_1", "status": "final"})
    assert card.apply(frame_for_event("event", "c1", status_only)) is True
    assert card.event.status == "final"
    assert card.event.result is not None
    assert card.event.result.positions[0].entrants[0].name == "A"

    # Live result correction (dead heat + future state) replaces the previous result.
    corrected = msgspec.json.encode(
        {
            "id": "evt_1",
            "status": "final",
            "result": {
                "state": "final",
                "completeness": "complete",
                "fieldSize": 8,
                "positionsReported": 2,
                "positions": [
                    {"place": 1, "entrantIds": ["ent_2", "ent_1"]},
                    {"place": 2, "entrantIds": []},
                ],
            },
        }
    )
    assert card.apply(frame_for_event("event", "c2", corrected)) is True
    assert card.event.result is not None
    assert card.event.result.state == "final"
    assert card.event.result.positions[0].entrant_ids == ["ent_2", "ent_1"]
    assert card.apply(frame_for_event("event", "c3", corrected)) is False

    # Unknown future result state coerces cleanly.
    future = msgspec.json.encode(
        {"id": "evt_1", "status": "final", "result": {"state": "protested", "positions": []}}
    )
    assert card.apply(frame_for_event("event", "c4", future)) is True
    assert card.event.result is not None and card.event.result.state == "unknown"


def test_event_snapshot_to_records_has_consistent_iso_timestamps() -> None:
    import json

    card = msgspec.json.decode(
        b'{"stream":{"cursor":"c"},"event":{"id":"evt_1","sport":"thoroughbred","name":"R1",'
        b'"scheduledStartAt":"2026-08-14T04:00:00Z","status":"open"},'
        b'"entrants":[{"id":"ent_1","eventId":"evt_1","competitorId":"c","name":"A","entryState":"listed"}],'
        b'"odds":[{"eventId":"evt_1","entrantId":"ent_1","market":"win",'
        b'"sourceId":"sportsbet","kind":"fixed",'
        b'"state":"available","confirmation":"confirmed","price":3.5,'
        b'"observedAt":"2026-08-14T03:55:00Z"}]}',
        type=EventSnapshot,
    )
    records = card.to_records()
    assert len(records) == 1
    assert isinstance(records[0]["scheduledStartAt"], str)
    assert records[0]["scheduledStartAt"] == "2026-08-14T04:00:00Z"
    assert records[0]["observedAt"] == "2026-08-14T03:55:00Z"
    assert records[0]["eventName"] == "R1"
    assert records[0]["entrantName"] == "A"
    assert json.loads(json.dumps(records))[0]["scheduledStartAt"] == "2026-08-14T04:00:00Z"


def test_enum_namespaces_narrow_and_page_slice_types_under_pyright(tmp_path) -> None:
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    snippet = tmp_path / "check_narrowing.py"
    snippet.write_text(
        "from typing import Literal\n"
        "from betwatch import Event, EventPage, EventStatus, EventStatuses, ScopeSnapshot\n"
        "def check(s: EventStatus, page: EventPage, snap: ScopeSnapshot) -> list[Event]:\n"
        "    if s == EventStatuses.OPEN:\n"
        "        narrow: Literal['open'] = s\n"
        "        _ = narrow\n"
        "    for ev in snap:\n"
        "        _ev: Event = ev\n"
        "        _ = _ev\n"
        "    return page[:2]\n"
    )
    res = subprocess.run(
        ["uv", "run", "pyright", str(snippet)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr
