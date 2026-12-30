from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import Any, Self, TypeAlias

import msgspec

from .._compat import decode_json
from .._odds_math import overround as _calc_overround
from .common import Model
from .competitor import CompetitorRef
from .coverage import Coverage, ExchangeMarket
from .entrant import Entrant
from .enums import MarketKey, ResponseOddsDepth
from .event import Event
from .market import Market
from .odds import Odds
from .stream import (
    CoverageFrame,
    EntrantFrame,
    EventFrame,
    MarketFrame,
    OddsFrame,
    OddsSetFrame,
    StreamEvent,
    StreamFrame,
)
from .summary import EventSummary, PriceSummary, SelectionSummary

__all__ = [
    "EventSnapshot",
    "EventSummary",
    "PriceSummary",
    "ScopeSnapshot",
    "SelectionSummary",
    "StreamContinuation",
]

OddsKey: TypeAlias = tuple[str, str, str, str]
_BucketKey: TypeAlias = tuple[str, str, str]
_EventMarketKey: TypeAlias = tuple[str, str]
_SUSPEND_STATUSES = frozenset({"closed", "interim", "abandoned", "cancelled", "unknown"})


def _is_stale_rev(incoming_rev: str | None, existing_rev: str | None) -> bool:
    return bool(incoming_rev and existing_rev and incoming_rev < existing_rev)


def _is_stale_timestamp(incoming: datetime | None, existing: datetime | None) -> bool:
    if incoming is None or existing is None:
        return False
    if (incoming.tzinfo is None) != (existing.tzinfo is None):
        return False
    return incoming < existing


def _entrant_eligible(entrant: Entrant) -> bool:
    return not (entrant.scratched or entrant.vacant or entrant.omitted)


def _entrant_by_id(owner: Any, entrant_id: str) -> Entrant | None:
    items, _, pos = _lookup_pos(owner, "entrants", entrant_id)
    if pos is None:
        return None
    return items[pos]


def _selection_eligible(owner: Any, selection: Entrant | str | None) -> bool:
    if selection is None:
        return True
    if isinstance(selection, Entrant):
        current = _entrant_by_id(owner, selection.id) or selection
        return _entrant_eligible(current)
    current = _entrant_by_id(owner, selection)
    return current is None or _entrant_eligible(current)


def _quote_entrant_eligible(owner: Any, quote: Odds) -> bool:
    if quote.entrant_id is None:
        return True
    current = _entrant_by_id(owner, quote.entrant_id)
    return current is None or _entrant_eligible(current)


def _trim_odds_to_top(quote: Odds) -> Odds:
    ex = quote.exchange
    if ex is None:
        return quote
    sp = ex.sp
    new_sp = (
        msgspec.structs.replace(sp, back=[], lay=[])
        if sp is not None and (sp.back or sp.lay)
        else sp
    )
    if len(ex.back) <= 1 and len(ex.lay) <= 1 and not ex.traded and new_sp is sp:
        return quote
    return msgspec.structs.replace(
        quote,
        exchange=msgspec.structs.replace(
            ex,
            back=ex.back[:1],
            lay=ex.lay[:1],
            traded=[],
            sp=new_sp,
        ),
    )


def _quote_allowed_by_event(quote: Odds, event: Event) -> bool:
    if event.status in _SUSPEND_STATUSES or event.status == "final":
        return False
    if event.status == "in_progress" and event.is_racing and quote.kind != "exchange":
        return False
    return True


def _overround_from_quotes(quotes: Sequence[Odds]) -> float | None:
    best_by_selection: dict[str, float] = {}
    for quote in quotes:
        price = _tradable_price(quote)
        if price is None or price < 1.0:
            continue
        sel = quote.selection
        prev = best_by_selection.get(sel)
        if prev is None or price > prev:
            best_by_selection[sel] = price
    if not best_by_selection:
        return None
    return _calc_overround(list(best_by_selection.values()))


def _tradable_price(quote: Odds) -> float | None:
    if quote.kind == "exchange":
        return quote.best_back
    return quote.price


def _is_tradable_quote(quote: Odds, event: Event) -> bool:
    if quote.status != "open":
        return False
    if not _quote_allowed_by_event(quote, event):
        return False
    if quote.kind == "exchange":
        return quote.best_back is not None or quote.best_lay is not None
    return quote.price is not None


def _fold_quote_for_event(quote: Odds, event: Event) -> Odds:
    if quote.status in ("withdrawn", "settled"):
        return quote
    status = event.status
    if status == "in_progress":
        if not event.is_racing or quote.kind == "exchange":
            return quote
        if quote.status == "open" or quote.price is not None:
            last_price = quote.price if quote.price is not None else quote.last_price
            return msgspec.structs.replace(
                quote, status="suspended", price=None, last_price=last_price
            )
        return quote
    if status in _SUSPEND_STATUSES:
        if quote.status not in ("open", "suspended"):
            return quote
        if quote.kind == "exchange" or quote.exchange is not None:
            ex = (
                msgspec.structs.replace(quote.exchange, back=[], lay=[])
                if quote.exchange is not None and (quote.exchange.back or quote.exchange.lay)
                else quote.exchange
            )
            if quote.status == "suspended" and quote.price is None and ex is quote.exchange:
                return quote
            return msgspec.structs.replace(quote, status="suspended", price=None, exchange=ex)
        if quote.status == "suspended" and quote.price is None:
            return quote
        last_price = quote.price if quote.price is not None else quote.last_price
        return msgspec.structs.replace(quote, status="suspended", price=None, last_price=last_price)
    if status == "final":
        if quote.status not in ("open", "suspended"):
            return quote
        if quote.kind == "exchange" or quote.exchange is not None:
            ex = (
                msgspec.structs.replace(quote.exchange, back=[], lay=[])
                if quote.exchange is not None and (quote.exchange.back or quote.exchange.lay)
                else quote.exchange
            )
            return msgspec.structs.replace(quote, status="settled", price=None, exchange=ex)
        last_price = quote.price if quote.price is not None else quote.last_price
        return msgspec.structs.replace(quote, status="settled", price=None, last_price=last_price)
    return quote


def _patch_event(event: Event, patch: StreamEvent) -> Event | None:
    if _is_stale_timestamp(patch.updated_at, event.updated_at):
        return None
    updates: dict[str, Any] = {}
    if patch.status != event.status:
        updates["status"] = patch.status
    if (
        patch.scheduled_start_at is not None
        and patch.scheduled_start_at != event.scheduled_start_at
    ):
        updates["scheduled_start_at"] = patch.scheduled_start_at
    if patch.actual_start_at is not None and patch.actual_start_at != event.actual_start_at:
        updates["actual_start_at"] = patch.actual_start_at
    if patch.updated_at is not None and patch.updated_at != event.updated_at:
        updates["updated_at"] = patch.updated_at
    if patch.result is not None and patch.result != event.result:
        updates["result"] = patch.result
    if not updates:
        return None
    return msgspec.structs.replace(event, **updates)


def _upsert_event(owner: Any, row: Event) -> bool:
    items, index, pos = _lookup_pos(owner, "events", row.id)
    if pos is None:
        index[row.id] = len(items)
        items.append(row)
        return True
    existing: Event = items[pos]
    if _is_stale_timestamp(row.updated_at, existing.updated_at):
        return False
    if existing == row:
        return False
    items[pos] = row
    return True


def _key(item: Any, attr: str) -> Any:
    if attr == "coverage":
        return (item.event_id, item.market, item.source_id)
    if attr == "markets":
        return (item.event_id, item.market)
    return item.id


def _lookup_pos(owner: Any, attr: str, key: Any) -> tuple[list[Any], dict[Any, int], int | None]:
    items: list[Any] = getattr(owner, attr)
    index: dict[Any, int] | None = owner.__dict__.get(attr)
    pos = index.get(key) if index is not None else None
    if (
        index is None
        or (pos is not None and (pos >= len(items) or _key(items[pos], attr) != key))
        or (pos is None and len(index) != len(items))
    ):
        index = {_key(item, attr): i for i, item in enumerate(items)}
        owner.__dict__[attr] = index
        pos = index.get(key)
    return items, index, pos


def _upsert(owner: Any, attr: str, row: Any, key: Any) -> bool:
    items, index, pos = _lookup_pos(owner, attr, key)
    if pos is None:
        index[key] = len(items)
        items.append(row)
        return True
    if items[pos] == row:
        return False
    items[pos] = row
    return True


def _upsert_entrant(owner: Any, row: Entrant) -> bool:
    items, index, pos = _lookup_pos(owner, "entrants", row.id)
    if pos is None:
        index[row.id] = len(items)
        items.append(row)
        return True
    existing: Entrant = items[pos]
    if _is_stale_timestamp(row.updated_at, existing.updated_at):
        return False
    updates: dict[str, Any] = {}
    if row.profile is None and existing.profile is not None:
        updates["profile"] = existing.profile
    if row.notes is None and existing.notes is not None:
        updates["notes"] = existing.notes
    if row.updated_at is None and existing.updated_at is not None:
        updates["updated_at"] = existing.updated_at
    if updates:
        row = msgspec.structs.replace(row, **updates)
    if existing == row:
        return False
    items[pos] = row
    return True


def _upsert_coverage(owner: Any, row: Coverage) -> bool:
    key = (row.event_id, row.market, row.source_id)
    items, index, pos = _lookup_pos(owner, "coverage", key)
    if pos is None:
        index[key] = len(items)
        items.append(row)
        return True
    existing: Coverage = items[pos]
    if _is_stale_rev(row.rev, existing.rev):
        return False
    updates: dict[str, Any] = {}
    if row.book is None and existing.book is not None:
        updates["book"] = existing.book
    elif (
        existing.book is not None
        and existing.book.first_full is not None
        and row.book is not None
        and row.book.first_full is None
    ):
        updates["book"] = msgspec.structs.replace(row.book, first_full=existing.book.first_full)
    if row.exchange is None and existing.exchange is not None:
        updates["exchange"] = existing.exchange
    if row.rev is None and existing.rev is not None:
        updates["rev"] = existing.rev
    if row.updated_at is None and existing.updated_at is not None:
        updates["updated_at"] = existing.updated_at
    if updates:
        row = msgspec.structs.replace(row, **updates)
    if existing == row:
        return False
    items[pos] = row
    return True


def _cache(owner: Any) -> dict[str, Any]:
    return owner.__dict__


class _IndexedOddsMixin:
    """Shared natural-key indexing and rev-fenced upsert for EventSnapshot & ScopeSnapshot."""

    odds: list[Odds]

    def invalidate_indexes(self) -> None:
        """Clear cached lookup indexes after direct mutation of `odds`/`entrants`/`coverage`/`markets`."""
        _cache(self).clear()

    def _rebuild_odds_indexes(
        self,
    ) -> tuple[
        dict[OddsKey, int],
        dict[_BucketKey, list[OddsKey]],
        dict[_EventMarketKey, list[OddsKey]],
        dict[str, list[OddsKey]],
    ]:
        items = self.odds
        primary: dict[OddsKey, int] = {}
        by_em: dict[_BucketKey, list[OddsKey]] = {}
        by_ev_mkt: dict[_EventMarketKey, list[OddsKey]] = {}
        by_event: dict[str, list[OddsKey]] = {}
        for i, item in enumerate(items):
            key = item.natural_key
            primary[key] = i
            bucket_key = (item.event_id, item.selection, item.market)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [key]
            else:
                bucket.append(key)
            em_key = (item.event_id, item.market)
            ev_mkt_bucket = by_ev_mkt.get(em_key)
            if ev_mkt_bucket is None:
                by_ev_mkt[em_key] = [key]
            else:
                ev_mkt_bucket.append(key)
            ev_bucket = by_event.get(item.event_id)
            if ev_bucket is None:
                by_event[item.event_id] = [key]
            else:
                ev_bucket.append(key)
        d = _cache(self)
        d["odds"] = primary
        d["_odds_by_em"] = by_em
        d["_odds_by_ev_mkt"] = by_ev_mkt
        d["_odds_by_event"] = by_event
        d["_odds_list"] = items
        d["_odds_len"] = len(items)
        d["_odds_first"] = items[0].natural_key if items else None
        d["_odds_last"] = items[-1].natural_key if items else None
        return primary, by_em, by_ev_mkt, by_event

    def _stamp_odds_meta(self, items: list[Odds]) -> None:
        d = _cache(self)
        d["_odds_list"] = items
        d["_odds_len"] = len(items)
        if items:
            d["_odds_first"] = items[0].natural_key
            d["_odds_last"] = items[-1].natural_key
        else:
            d["_odds_first"] = None
            d["_odds_last"] = None

    def _odds_indexes(
        self,
    ) -> tuple[
        dict[OddsKey, int],
        dict[_BucketKey, list[OddsKey]],
        dict[_EventMarketKey, list[OddsKey]],
        dict[str, list[OddsKey]],
    ]:
        items = self.odds
        d = _cache(self)
        primary: dict[OddsKey, int] | None = d.get("odds")
        if (
            primary is None
            or "_odds_by_ev_mkt" not in d
            or "_odds_by_event" not in d
            or d.get("_odds_list") is not items
            or d.get("_odds_len") != len(items)
            or (
                items
                and (
                    d.get("_odds_first") != items[0].natural_key
                    or d.get("_odds_last") != items[-1].natural_key
                )
            )
        ):
            return self._rebuild_odds_indexes()
        return primary, d["_odds_by_em"], d["_odds_by_ev_mkt"], d["_odds_by_event"]

    def _resolve_keys(self, primary: dict[OddsKey, int], keys: list[OddsKey]) -> list[Odds] | None:
        items = self.odds
        n = len(items)
        out: list[Odds] = []
        for key in keys:
            pos = primary.get(key)
            if pos is None or pos >= n:
                return None
            quote = items[pos]
            if quote.natural_key != key:
                return None
            out.append(quote)
        return out

    def _bucket_quotes_for(self, event_id: str, selection: str, market: MarketKey) -> list[Odds]:
        primary, by_em, _, _ = self._odds_indexes()
        bucket = by_em.get((event_id, selection, market))
        if not bucket:
            return []
        resolved = self._resolve_keys(primary, bucket)
        if resolved is not None:
            return resolved
        primary, by_em, _, _ = self._rebuild_odds_indexes()
        bucket = by_em.get((event_id, selection, market))
        return [self.odds[primary[k]] for k in bucket] if bucket else []

    def _event_market_quotes_for(self, event_id: str, market: MarketKey) -> list[Odds]:
        primary, _, by_ev_mkt, _ = self._odds_indexes()
        bucket = by_ev_mkt.get((event_id, market))
        if not bucket:
            return []
        resolved = self._resolve_keys(primary, bucket)
        if resolved is not None:
            return resolved
        primary, _, by_ev_mkt, _ = self._rebuild_odds_indexes()
        bucket = by_ev_mkt.get((event_id, market))
        return [self.odds[primary[k]] for k in bucket] if bucket else []

    def _trim_to_top_depth(self) -> None:
        items = self.odds
        for i, quote in enumerate(items):
            trimmed = _trim_odds_to_top(quote)
            if trimmed is not quote:
                items[i] = trimmed
        _cache(self)["_depth"] = "top"

    def _upsert_odds_row(
        self,
        row: Odds,
        *,
        event: Event | None = None,
        defer_meta: bool = False,
    ) -> bool:
        items = self.odds
        d = _cache(self)
        withdrawn_revs: dict[OddsKey, str] = d.setdefault("_withdrawn_revs", {})
        key = row.natural_key
        if row.status != "withdrawn":
            if event is not None:
                row = _fold_quote_for_event(row, event)
            if d.get("_depth") == "top":
                row = _trim_odds_to_top(row)
        primary: dict[OddsKey, int] | None = d.get("odds")
        if primary is not None and d.get("_odds_list") is items and "_odds_by_event" in d:
            pos = primary.get(key)
            if pos is not None and pos < len(items) and items[pos].natural_key == key:
                old = items[pos]
                if _is_stale_rev(row.rev, old.rev):
                    return False
                if row.status != "withdrawn":
                    if old == row:
                        return False
                    items[pos] = row
                    withdrawn_revs.pop(key, None)
                    return True
        primary, by_em, by_ev_mkt, by_event = self._odds_indexes()
        pos = primary.get(key)
        if pos is not None and (pos >= len(items) or items[pos].natural_key != key):
            primary, by_em, by_ev_mkt, by_event = self._rebuild_odds_indexes()
            pos = primary.get(key)

        if row.status == "withdrawn":
            if pos is None:
                tomb_rev = withdrawn_revs.get(key)
                if row.rev and not _is_stale_rev(row.rev, tomb_rev):
                    withdrawn_revs[key] = row.rev
                return False
            old = items[pos]
            if _is_stale_rev(row.rev, old.rev):
                return False
            last = items.pop()
            if pos < len(items):
                items[pos] = last
                primary[last.natural_key] = pos
            del primary[key]
            bucket_key = (old.event_id, old.selection, old.market)
            old_bucket = by_em.get(bucket_key)
            if old_bucket is not None:
                try:
                    old_bucket.remove(key)
                except ValueError:
                    pass
                if not old_bucket:
                    del by_em[bucket_key]
            em_key = (old.event_id, old.market)
            old_ev_mkt = by_ev_mkt.get(em_key)
            if old_ev_mkt is not None:
                try:
                    old_ev_mkt.remove(key)
                except ValueError:
                    pass
                if not old_ev_mkt:
                    del by_ev_mkt[em_key]
            old_ev = by_event.get(old.event_id)
            if old_ev is not None:
                try:
                    old_ev.remove(key)
                except ValueError:
                    pass
                if not old_ev:
                    del by_event[old.event_id]
            tomb_rev = row.rev or old.rev
            if tomb_rev:
                withdrawn_revs[key] = tomb_rev
            if not defer_meta:
                self._stamp_odds_meta(items)
            return True

        if pos is None:
            tomb_rev = withdrawn_revs.get(key)
            if tomb_rev is not None and (row.rev is None or row.rev <= tomb_rev):
                return False
            primary[key] = len(items)
            items.append(row)
            bucket_key = (row.event_id, row.selection, row.market)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [key]
            else:
                bucket.append(key)
            em_key = (row.event_id, row.market)
            ev_mkt_bucket = by_ev_mkt.get(em_key)
            if ev_mkt_bucket is None:
                by_ev_mkt[em_key] = [key]
            else:
                ev_mkt_bucket.append(key)
            ev_bucket = by_event.get(row.event_id)
            if ev_bucket is None:
                by_event[row.event_id] = [key]
            else:
                ev_bucket.append(key)
            withdrawn_revs.pop(key, None)
            if not defer_meta:
                self._stamp_odds_meta(items)
            return True

        old = items[pos]
        if _is_stale_rev(row.rev, old.rev):
            return False
        if old == row:
            return False
        items[pos] = row
        withdrawn_revs.pop(key, None)
        if not defer_meta:
            self._stamp_odds_meta(items)
        return True

    def _fold_odds_for_event(self, event: Event) -> bool:
        items = self.odds
        if not items:
            return False
        primary, _, _, by_event = self._odds_indexes()
        keys = by_event.get(event.id)
        if not keys:
            return False
        n = len(items)
        changed = False
        for key in keys:
            pos = primary.get(key)
            if pos is None or pos >= n or items[pos].natural_key != key:
                primary, _, _, by_event = self._rebuild_odds_indexes()
                keys = by_event.get(event.id) or []
                return self._fold_event_keys(items, primary, keys, event)
            quote = items[pos]
            folded = _fold_quote_for_event(quote, event)
            if folded != quote:
                items[pos] = folded
                changed = True
        return changed

    @staticmethod
    def _fold_event_keys(
        items: list[Odds],
        primary: dict[OddsKey, int],
        keys: list[OddsKey],
        event: Event,
    ) -> bool:
        changed = False
        for key in keys:
            pos = primary[key]
            quote = items[pos]
            folded = _fold_quote_for_event(quote, event)
            if folded != quote:
                items[pos] = folded
                changed = True
        return changed


class StreamContinuation(Model):
    """Exact server-issued scope for following a REST snapshot.

    Carries the cursor *and* the filters that produced it. Filters are part of
    a cursor's identity, so `client.follow()` replays these rather than asking
    the caller to restate them — restating them is how they drift and how you
    earn a `cursor_scope_changed`.

    An event snapshot scopes by `event`; a scope snapshot may scope by `sport`,
    `country`, `competition`, `meeting` or `venue` instead, so no single filter
    is guaranteed.
    """

    cursor: str
    event: list[str] = []
    source: list[str] = []
    sport: list[str] = []
    country: list[str] = []
    competition: list[str] = []
    meeting: list[str] = []
    venue: list[str] = []
    market: list[str] = []
    outcome: list[str] = []
    market_kind: list[str] = []
    main_only: bool = False
    entrant: list[str] = []
    start_from: str | None = None
    start_to: str | None = None
    depth: ResponseOddsDepth | None = None
    rollup: float | None = None
    frames: list[str] = []
    url: str | None = None

    def __post_init__(self) -> None:
        if not self.cursor.strip():
            raise ValueError("stream.cursor must be non-empty")

    @classmethod
    def from_json(cls, value: bytes | str) -> Self:
        """Restore a continuation persisted with :meth:`to_json`."""
        return decode_json(value, cls)


class ScopeSnapshot(_IndexedOddsMixin, Model, dict=True, gc=True):
    """One page of current state for a filter scope, plus the stream handoff.

    ```python
    scope = RacingScope(sport="thoroughbred", country="au")
    snap = client.snapshot(scope)
    with client.follow(snap) as live:
        for frame in live:
            snap.apply(frame)
    ```
    """

    stream: StreamContinuation
    events: list[Event] = []
    entrants: list[Entrant] = []
    participants: list[CompetitorRef] = []
    markets: list[Market] = []
    odds: list[Odds] = []
    coverage: list[Coverage] = []
    next: str | None = None
    previous: str | None = None

    def __iter__(self) -> Iterator[Event]:
        return iter(self.events)

    def __len__(self) -> int:
        return len(self.events)

    def _event_by_id(self, event_id: str) -> Event | None:
        items, _, pos = _lookup_pos(self, "events", event_id)
        if pos is None:
            return None
        return items[pos]

    def merge(self, other: ScopeSnapshot) -> Self:
        """Merge another snapshot page (from `client.snapshot_page()`) into this scope."""
        for ev in other.events:
            _upsert_event(self, ev)
        for ent in other.entrants:
            _upsert_entrant(self, ent)
        for participant in other.participants:
            _upsert(self, "participants", participant, participant.id)
        for mkt in other.markets:
            _upsert(self, "markets", mkt, (mkt.event_id, mkt.market))
        if other.odds:
            self._odds_indexes()
            for quote in other.odds:
                self._upsert_odds_row(
                    quote, event=self._event_by_id(quote.event_id), defer_meta=True
                )
            self._stamp_odds_meta(self.odds)
        for cov in other.coverage:
            _upsert_coverage(self, cov)
        self.next = other.next
        return self

    def event_for(self, event_id: str) -> Event | None:
        """O(1) lookup for an event in this scope."""
        return self._event_by_id(event_id)

    def entrant_for(self, entrant_id: str) -> Entrant | None:
        """O(1) lookup for an entrant in this scope."""
        return _entrant_by_id(self, entrant_id)

    def active_entrants(self, event: Event | str) -> list[Entrant]:
        """Eligible entrants (not scratched, vacant, or omitted) for one event."""
        event_id = event.id if isinstance(event, Event) else event
        return [e for e in self.entrants if e.event_id == event_id and _entrant_eligible(e)]

    def market_for(self, event: Event | str, market: MarketKey) -> Market | None:
        """O(1) lookup for a canonical market on one event."""
        event_id = event.id if isinstance(event, Event) else event
        items, _, pos = _lookup_pos(self, "markets", (event_id, market))
        return items[pos] if pos is not None else None

    def coverage_for(
        self, event: Event | str, source: str, *, market: MarketKey = "win"
    ) -> Coverage | None:
        """O(1) lookup for one source's coverage on an event market."""
        event_id = event.id if isinstance(event, Event) else event
        items, _, pos = _lookup_pos(self, "coverage", (event_id, market, source))
        return items[pos] if pos is not None else None

    def exchange_market(
        self, event: Event | str, *, market: MarketKey = "win", source: str = "betfair"
    ) -> ExchangeMarket | None:
        """O(1) lookup for hoisted exchange market metadata (`Coverage.exchange`)."""
        cov = self.coverage_for(event, source, market=market)
        return cov.exchange if cov is not None else None

    def quotes(
        self,
        event: Event | str,
        selection: Entrant | str | None = None,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> list[Odds]:
        """Available, domain-aware quotes for one event in this scope."""
        if selection is not None and not _selection_eligible(self, selection):
            return []
        event_id = event.id if isinstance(event, Event) else event
        ev = self._event_by_id(event_id) or (event if isinstance(event, Event) else None)
        sel = selection.id if isinstance(selection, Entrant) else selection
        candidates = (
            self._bucket_quotes_for(event_id, sel, market)
            if sel
            else self._event_market_quotes_for(event_id, market)
        )
        out: list[Odds] = []
        for quote in candidates:
            if source and quote.source_id != source:
                continue
            if not _quote_entrant_eligible(self, quote):
                continue
            if ev is not None:
                if not _is_tradable_quote(quote, ev):
                    continue
            else:
                if quote.status != "open":
                    continue
                if quote.kind == "exchange":
                    if quote.best_back is None and quote.best_lay is None:
                        continue
                elif quote.price is None:
                    continue
            out.append(quote)
        return out

    def best_price(
        self,
        event: Event | str,
        selection: Entrant | str,
        *,
        market: MarketKey = "win",
    ) -> float | None:
        best: float | None = None
        for quote in self.quotes(event, selection, market=market):
            price = _tradable_price(quote)
            if price is not None and (best is None or price > best):
                best = price
        return best

    def lowest_price(
        self,
        event: Event | str,
        selection: Entrant | str,
        *,
        market: MarketKey = "win",
    ) -> float | None:
        lowest: float | None = None
        for quote in self.quotes(event, selection, market=market):
            price = _tradable_price(quote)
            if price is not None and (lowest is None or price < lowest):
                lowest = price
        return lowest

    def best_lay(
        self,
        event: Event | str,
        selection: Entrant | str,
        *,
        market: MarketKey = "win",
    ) -> float | None:
        """Lowest tradable exchange lay price across sources for `selection`."""
        best: float | None = None
        for quote in self.quotes(event, selection, market=market):
            lay = quote.best_lay
            if lay is not None and (best is None or lay < best):
                best = lay
        return best

    def price(
        self,
        event: Event | str,
        selection: Entrant | str,
        source: str,
        *,
        market: MarketKey = "win",
    ) -> float | None:
        for quote in self.quotes(event, selection, market=market, source=source):
            return _tradable_price(quote)
        return None

    def prices_by_source(
        self,
        event: Event | str,
        selection: Entrant | str,
        *,
        market: MarketKey = "win",
    ) -> dict[str, float]:
        """Map `source_id -> tradable price` for `selection` in `market`."""
        out: dict[str, float] = {}
        for quote in self.quotes(event, selection, market=market):
            price = _tradable_price(quote)
            if price is not None:
                out[quote.source_id] = price
        return out

    def market_overround(
        self,
        event: Event | str,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> float | None:
        """Market overround (`sum(1/p) - 1.0`) for `source`, or best-of-market when `source=None`."""
        return _overround_from_quotes(self.quotes(event, market=market, source=source))

    def apply(self, frame: StreamFrame) -> bool:
        """Merge one live frame into this scope snapshot. Returns True if anything changed."""
        if isinstance(frame, OddsFrame):
            row = frame.data
            return self._upsert_odds_row(row, event=self._event_by_id(row.event_id))
        if isinstance(frame, OddsSetFrame):
            changed = False
            for row in frame.data.items:
                changed = (
                    self._upsert_odds_row(row, event=self._event_by_id(row.event_id)) or changed
                )
            return changed
        if isinstance(frame, MarketFrame):
            row = frame.data
            return _upsert(self, "markets", row, (row.event_id, row.market))
        if isinstance(frame, EntrantFrame):
            return _upsert_entrant(self, frame.data)
        if isinstance(frame, CoverageFrame):
            return _upsert_coverage(self, frame.data)
        if isinstance(frame, EventFrame):
            patch = frame.data
            items, _, pos = _lookup_pos(self, "events", patch.id)
            if pos is None:
                return False
            old_event = items[pos]
            updated = _patch_event(old_event, patch)
            if updated is None:
                return False
            items[pos] = updated
            if updated.status != old_event.status:
                self._fold_odds_for_event(updated)
            return True
        return False

    def to_records(self) -> list[dict[str, Any]]:
        """One row per current odds quote, denormalized with event and runner names."""
        if not self.odds:
            return []
        event_meta = {
            ev.id: (ev.name, msgspec.to_builtins(ev.scheduled_start_at)) for ev in self.events
        }
        entrant_names = {entrant.id: entrant.name for entrant in self.entrants}
        rows: list[dict[str, Any]] = msgspec.to_builtins(self.odds)
        for quote, row in zip(self.odds, rows, strict=True):
            meta = event_meta.get(quote.event_id)
            if meta is not None:
                row["eventName"], row["scheduledStartAt"] = meta
            if quote.entrant_id is not None:
                row["entrantName"] = entrant_names.get(quote.entrant_id)
        return rows


class EventSnapshot(_IndexedOddsMixin, Model, dict=True, gc=True):
    """One event's full card, canonical markets, quotes, coverage, and stream handoff.

    Every event snapshot carries a non-nullable `stream` continuation for
    `client.follow(card)`. Keep the card current by applying live frames:

    ```python
    card = client.events.snapshot(event_id)
    with client.follow(card) as live:
        for frame in live:
            if card.apply(frame):
                print(card.best_price(card.entrants[0]))
    ```
    """

    stream: StreamContinuation
    event: Event
    entrants: list[Entrant] = []
    participants: list[CompetitorRef] = []
    markets: list[Market] = []
    odds: list[Odds] = []
    coverage: list[Coverage] = []

    def active_entrants(self) -> list[Entrant]:
        """Eligible entrants (not scratched, vacant, or omitted)."""
        return [e for e in self.entrants if _entrant_eligible(e)]

    def entrant_for(self, entrant_id: str) -> Entrant | None:
        """O(1) lookup for an entrant on this card."""
        return _entrant_by_id(self, entrant_id)

    def market_for(self, market: MarketKey) -> Market | None:
        """O(1) lookup for a canonical market on this card."""
        items, _, pos = _lookup_pos(self, "markets", (self.event.id, market))
        return items[pos] if pos is not None else None

    def coverage_for(self, source: str, *, market: MarketKey = "win") -> Coverage | None:
        """O(1) lookup for one source's coverage on `market`."""
        items, _, pos = _lookup_pos(self, "coverage", (self.event.id, market, source))
        return items[pos] if pos is not None else None

    def exchange_market(
        self, *, market: MarketKey = "win", source: str = "betfair"
    ) -> ExchangeMarket | None:
        """O(1) lookup for hoisted exchange market metadata (`Coverage.exchange`)."""
        cov = self.coverage_for(source, market=market)
        return cov.exchange if cov is not None else None

    def quotes(
        self,
        entrant: Entrant | str | None = None,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> list[Odds]:
        """Available, domain-aware quotes.

        `entrant` accepts an `Entrant`, a racing `entrant_id`, or a sports
        `outcome_key`. Respects `event.status`: on racing events, `in_progress`
        excludes fixed/tote quotes while keeping exchange quotes live; on sports
        events, `in_progress` keeps all available quotes live; `closed`,
        `interim`, `final`, `abandoned`, `cancelled`, and `unknown` exclude all
        quotes.

        For an age-bounded comparison use `client.events.summary(event_id)`.
        """
        if entrant is not None and not _selection_eligible(self, entrant):
            return []
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        candidates = (
            self._bucket_quotes_for(self.event.id, selection, market)
            if selection
            else self._event_market_quotes_for(self.event.id, market)
        )
        out: list[Odds] = []
        for quote in candidates:
            if source and quote.source_id != source:
                continue
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            out.append(quote)
        return out

    def best_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        if not _selection_eligible(self, entrant):
            return None
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        best: float | None = None
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            price = _tradable_price(quote)
            if price is not None and (best is None or price > best):
                best = price
        return best

    def lowest_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        if not _selection_eligible(self, entrant):
            return None
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        lowest: float | None = None
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            price = _tradable_price(quote)
            if price is not None and (lowest is None or price < lowest):
                lowest = price
        return lowest

    def best_lay(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        """Lowest tradable exchange lay price across sources for `entrant`."""
        if not _selection_eligible(self, entrant):
            return None
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        best: float | None = None
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            lay = quote.best_lay
            if lay is not None and (best is None or lay < best):
                best = lay
        return best

    def price(
        self, entrant: Entrant | str, source: str, *, market: MarketKey = "win"
    ) -> float | None:
        if not _selection_eligible(self, entrant):
            return None
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if quote.source_id != source:
                continue
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            return _tradable_price(quote)
        return None

    def prices_by_source(
        self, entrant: Entrant | str, *, market: MarketKey = "win"
    ) -> dict[str, float]:
        """Map `source_id -> tradable price` for `entrant` in `market`."""
        if not _selection_eligible(self, entrant):
            return {}
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        out: dict[str, float] = {}
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _quote_entrant_eligible(self, quote):
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            price = _tradable_price(quote)
            if price is not None:
                out[quote.source_id] = price
        return out

    def market_overround(
        self, *, market: MarketKey = "win", source: str | None = None
    ) -> float | None:
        """Market overround (`sum(1/p) - 1.0`) for `source`, or best-of-market when `source=None`."""
        return _overround_from_quotes(self.quotes(market=market, source=source))

    def apply(self, frame: StreamFrame) -> bool:
        """Merge one live frame into this card. Returns True if it changed anything.

        - `OddsFrame` / `OddsSetFrame`: upserted by natural 4-tuple key with
          monotonic `rev` fencing (`frame.rev < current.rev` ignored; equal-rev
          updates accepted), event-status folding, and `withdrawn` tombstone
          revision guards preventing resurrection by stale frames.
        - `CoverageFrame`: upserted by `(event_id, market, source_id)` with
          monotonic `rev` fencing and preservation of `book`, `book.first_full`,
          and `exchange` metadata when omitted.
        - `MarketFrame`: upserted by `(event_id, market)`.
        - `EntrantFrame`: upserted by `id` with `updated_at` freshness guard,
          preserving `profile` and `notes`.
        - `EventFrame`: updates `status`, `scheduled_start_at`, `actual_start_at`,
          `result`, `updated_at` (guarded by `updated_at`), and folds held quote
          states according to event domain (`racing` vs `fixture`).
        """
        if isinstance(frame, OddsFrame):
            return frame.data.event_id == self.event.id and self._upsert_odds_row(
                frame.data, event=self.event
            )
        if isinstance(frame, OddsSetFrame):
            changed = False
            for row in frame.data.items:
                if row.event_id == self.event.id:
                    changed = self._upsert_odds_row(row, event=self.event) or changed
            return changed
        if isinstance(frame, MarketFrame):
            row = frame.data
            return row.event_id == self.event.id and _upsert(
                self, "markets", row, (row.event_id, row.market)
            )
        if isinstance(frame, EntrantFrame):
            row = frame.data
            return row.event_id == self.event.id and _upsert_entrant(self, row)
        if isinstance(frame, CoverageFrame):
            row = frame.data
            return row.event_id == self.event.id and _upsert_coverage(self, row)
        if isinstance(frame, EventFrame):
            patch = frame.data
            if patch.id != self.event.id:
                return False
            old_status = self.event.status
            updated = _patch_event(self.event, patch)
            if updated is None:
                return False
            self.event = updated
            if updated.status != old_status:
                self._fold_odds_for_event(updated)
            return True
        return False

    def to_records(self) -> list[dict[str, Any]]:
        """One row per current odds quote, denormalized for a DataFrame."""
        if not self.odds:
            return []
        names = {entrant.id: entrant.name for entrant in self.entrants}
        rows: list[dict[str, Any]] = msgspec.to_builtins(self.odds)
        event_name = self.event.name
        scheduled_start_at = msgspec.to_builtins(self.event.scheduled_start_at)
        for quote, row in zip(self.odds, rows, strict=True):
            row["eventName"] = event_name
            row["scheduledStartAt"] = scheduled_start_at
            if quote.entrant_id is not None:
                row["entrantName"] = names.get(quote.entrant_id)
        return rows
