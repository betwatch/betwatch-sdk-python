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

from .types.coverage import Coverage, CoverageBook
from .types.entrant import Deduction, Entrant
from .types.event import EventResult
from .types.odds import Exchange, Odds
from .types.stream import (
    CoverageFrame,
    EntrantFrame,
    EventFrame,
    OddsFrame,
    OddsSetFrame,
    StreamEvent,
    StreamFrame,
)

_Key: TypeAlias = tuple[str | int | None, ...]


def _exchange_sig(exchange: Exchange) -> Any:
    matched = (
        (exchange.matched.amount_cents, exchange.matched.currency) if exchange.matched else None
    )
    market_matched = (
        (exchange.market_matched.amount_cents, exchange.market_matched.currency)
        if exchange.market_matched
        else None
    )
    return (
        exchange.market_state,
        exchange.outcome_state,
        exchange.in_play,
        exchange.last,
        exchange.starting_price,
        exchange.near_starting_price,
        exchange.far_starting_price,
        matched,
        market_matched,
        [(level.price, level.size) for level in exchange.back],
        [(level.price, level.size) for level in exchange.lay],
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


def _identity(item: Any) -> tuple[_Key, Any] | None:
    """The thing's identity, and the compact immutable state that makes it 'changed'."""
    if isinstance(item, Odds):
        ex = item.exchange
        return (
            ("odds", item.id),
            (
                item.price,
                item.state,
                item.confirmation,
                item.best_back,
                item.best_lay,
                item.last,
                _exchange_sig(ex) if ex is not None else None,
            ),
        )
    if isinstance(item, StreamEvent):
        return ("event", item.id), (item.status, item.start_at, _result_sig(item.result))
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
        return (
            ("coverage", item.event_id, item.key, item.places_paid, item.source_id),
            (item.state, item.market_state, item.observed_state, _book_sig(item.book)),
        )
    return None


def _payload(item: Any) -> Any:
    if isinstance(
        item,
        (OddsFrame, EventFrame, EntrantFrame, CoverageFrame),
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
            row = item.data
            key: _Key = ("odds", row.id)
            ex = row.exchange
            value: Any = (
                row.price,
                row.state,
                row.confirmation,
                row.best_back,
                row.best_lay,
                row.last,
                _exchange_sig(ex) if ex is not None else None,
            )
            previous = self._seen.get(key, _MISSING)
            self._seen[key] = value
            return previous is _MISSING or previous != value
        if isinstance(item, Odds):
            key = ("odds", item.id)
            ex = item.exchange
            value = (
                item.price,
                item.state,
                item.confirmation,
                item.best_back,
                item.best_lay,
                item.last,
                _exchange_sig(ex) if ex is not None else None,
            )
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
