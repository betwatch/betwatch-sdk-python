"""Drop republished state that has not actually changed.

The stream republishes current state — on bootstrap, on reconnect, and when a
source re-asserts a price it already sent. Almost every consumer wants "tell me
what moved", and writing that by hand means knowing which field of each frame
counts as its state: a price for odds, a status/result for an event, scratched,
entry state and racing details for a runner, state and book for coverage. That
knowledge belongs here, not in every caller.

    tracker = ChangeTracker()
    for frame in stream:
        if tracker.changed(frame):
            ...  # first sight of this thing, or a real change

`changed()` also accepts an `Odds` row, so a caller unpacking `odds_set` with
`iter_odds()` can filter per row rather than per frame.
"""

from __future__ import annotations

from typing import Any, TypeAlias

from .types.coverage import Coverage, CoverageBook, ExchangeMarket
from .types.entrant import Deduction, Entrant
from .types.event import EventResult
from .types.market import Market
from .types.odds import ExchangeRunner, ExchangeSP, Odds
from .types.stream import (
    CoverageFrame,
    EntrantFrame,
    EventFrame,
    MarketFrame,
    OddsFrame,
    OddsSetFrame,
    StreamEvent,
    StreamFrame,
)

_Key: TypeAlias = tuple[str | int | None, ...]


def _sp_sig(sp: ExchangeSP | None) -> Any:
    if sp is None:
        return None
    return (sp.actual, sp.near, sp.far, tuple(sp.back), tuple(sp.lay))


def _exchange_runner_sig(exchange: ExchangeRunner) -> Any:
    return (
        exchange.status,
        exchange.last,
        exchange.matched,
        _sp_sig(exchange.sp),
        tuple(exchange.back),
        tuple(exchange.lay),
    )


def _exchange_market_sig(exchange: ExchangeMarket | None) -> Any:
    if exchange is None:
        return None
    return (
        exchange.market_id,
        exchange.status,
        exchange.in_play,
        exchange.currency,
        exchange.matched,
        exchange.bsp_market,
        exchange.bsp_reconciled,
        exchange.version,
        exchange.number_of_active_runners,
    )


def _book_sig(book: CoverageBook | None) -> Any:
    if book is None:
        return None
    return (book.status, book.active, book.priced, book.full_at)


def _result_sig(result: EventResult | None) -> Any:
    if result is None:
        return None
    # Match server-side dedupe: ignore updated_at and snapshot-only entrants enrichment.
    return (
        result.state,
        result.completeness,
        result.field_size,
        result.positions_reported,
        tuple((pos.place, tuple(pos.entrant_ids)) for pos in result.positions),
    )


def _deduction_sig(deduction: Deduction | None) -> Any:
    if deduction is None:
        return None
    return (
        deduction.kind,
        deduction.win_cents,
        deduction.place_cents,
        deduction.win_min,
        deduction.win_max,
        deduction.place_min,
        deduction.place_max,
    )


def _odds_sig(row: Odds) -> tuple[_Key, Any]:
    ex = row.exchange
    return (
        ("odds", row.event_id, row.market, row.selection, row.source_id),
        (
            row.kind,
            row.price,
            row.last_price,
            row.state,
            row.confirmation,
            row.places_paid,
            _exchange_runner_sig(ex) if ex is not None else None,
        ),
    )


def _identity(item: Any) -> tuple[_Key, Any] | None:
    """The thing's identity, and the compact immutable state that makes it 'changed'."""
    if isinstance(item, Odds):
        return _odds_sig(item)
    if isinstance(item, StreamEvent):
        return (
            ("event", item.id),
            (
                item.status,
                item.scheduled_start_at,
                item.actual_start_at,
                _result_sig(item.result),
            ),
        )
    if isinstance(item, Market):
        return (
            ("market", item.event_id, item.market),
            (
                item.state,
                item.places_paid,
                item.line,
                item.main,
                item.main_line,
                tuple((o.key, o.label, o.line) for o in item.outcomes),
            ),
        )
    if isinstance(item, Entrant):
        racing = item.racing
        return (
            ("entrant", item.id),
            (
                item.scratched,
                item.entry_state,
                item.vacant,
                racing.number,
                racing.barrier,
                racing.rider.name if racing.rider is not None else None,
                racing.trainer.name if racing.trainer is not None else None,
                racing.gear,
                racing.blinkers,
                racing.emergency,
                _deduction_sig(racing.deduction),
            ),
        )
    if isinstance(item, Coverage):
        ew = (
            (item.each_way.places, item.each_way.fraction_num, item.each_way.fraction_den)
            if item.each_way is not None
            else None
        )
        terms = (
            (
                item.terms.bog,
                item.terms.nrnb,
                item.terms.extra_places,
                item.terms.sp_available,
            )
            if item.terms is not None
            else None
        )
        return (
            ("coverage", item.event_id, item.market, item.source_id),
            (
                item.state,
                item.market_state,
                item.observed_state,
                item.places_paid,
                ew,
                terms,
                _book_sig(item.book),
                _exchange_market_sig(item.exchange),
            ),
        )
    return None


def _payload(item: Any) -> Any:
    if isinstance(
        item,
        (OddsFrame, EventFrame, MarketFrame, EntrantFrame, CoverageFrame),
    ):
        return item.data
    return item


class ChangeTracker:
    """Remembers the last state of everything it has been shown.

    Not thread-safe, and stores compact immutable signatures so nested ladders,
    histories, and `first_full` snapshots are not retained in memory.
    Call `clear()` after a resync, where the SDK's state is no longer valid.
    """

    def __init__(self) -> None:
        self._seen: dict[_Key, Any] = {}

    def changed(self, item: StreamFrame | Odds | Any) -> bool:
        """True if this is new or its state moved. Unknown kinds are always new."""
        if isinstance(item, OddsFrame):
            key, value = _odds_sig(item.data)
            previous = self._seen.get(key, _MISSING)
            self._seen[key] = value
            return previous is _MISSING or previous != value
        if isinstance(item, Odds):
            key, value = _odds_sig(item)
            previous = self._seen.get(key, _MISSING)
            self._seen[key] = value
            return previous is _MISSING or previous != value
        if isinstance(item, OddsSetFrame):
            # Record every row in the set; never short-circuit with `any()`.
            any_changed = False
            for row in item.data.items:
                if self.changed(row):
                    any_changed = True
            return any_changed
        identified = _identity(_payload(item))
        if identified is None:
            return True
        key, value = identified
        previous = self._seen.get(key, _MISSING)
        self._seen[key] = value
        return previous is _MISSING or previous != value

    def clear(self) -> None:
        """Forget everything. Use on resync, when replayed state is unreliable."""
        self._seen.clear()

    def __len__(self) -> int:
        return len(self._seen)


_MISSING = object()
