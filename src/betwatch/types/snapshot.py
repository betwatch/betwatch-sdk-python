from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Self, TypeAlias

import msgspec

from .common import Model, to_records
from .competitor import CompetitorRef
from .coverage import Coverage
from .entrant import Entrant
from .enums import MarketKey, OddsDepth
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
from .summary import EventSummary, PriceSummary, RunnerPrices, SelectionSummary

__all__ = [
    "EventSnapshot",
    "EventSummary",
    "PriceSummary",
    "RunnerPrices",
    "ScopeSnapshot",
    "SelectionSummary",
    "StreamContinuation",
]

OddsKey: TypeAlias = tuple[str, str, str, str]
_BucketKey: TypeAlias = tuple[str, str, str]
_SUSPEND_STATUSES = frozenset({"closed", "interim", "abandoned", "cancelled", "unknown"})


def _is_stale_rev(incoming_rev: str | None, existing_rev: str | None) -> bool:
    return bool(incoming_rev and existing_rev and incoming_rev <= existing_rev)


def _quote_allowed_by_event(quote: Odds, event: Event) -> bool:
    if event.status in _SUSPEND_STATUSES or event.status == "final":
        return False
    if event.status == "in_progress" and event.is_racing and quote.kind != "exchange":
        return False
    return True


def _tradable_price(quote: Odds) -> float | None:
    if quote.kind == "exchange":
        return quote.best_back
    return quote.price


def _is_tradable_quote(quote: Odds, event: Event) -> bool:
    if quote.state != "available" or quote.confirmation not in (None, "confirmed"):
        return False
    if not _quote_allowed_by_event(quote, event):
        return False
    if quote.kind == "exchange":
        return quote.best_back is not None or quote.best_lay is not None
    return quote.price is not None


def _fold_quote_for_event(quote: Odds, event: Event) -> Odds:
    if quote.state != "available":
        return quote
    status = event.status
    if status == "in_progress":
        if not event.is_racing or quote.kind == "exchange":
            return quote
        if quote.price is not None:
            return msgspec.structs.replace(
                quote, state="suspended", price=None, last_price=quote.price
            )
        return msgspec.structs.replace(quote, state="suspended")
    if status in _SUSPEND_STATUSES:
        if quote.kind == "exchange" or quote.exchange is not None:
            ex = (
                msgspec.structs.replace(quote.exchange, back=[], lay=[])
                if quote.exchange is not None
                else None
            )
            return msgspec.structs.replace(quote, state="suspended", exchange=ex)
        if quote.price is not None:
            return msgspec.structs.replace(
                quote, state="suspended", price=None, last_price=quote.price
            )
        return msgspec.structs.replace(quote, state="suspended")
    if status == "final":
        if quote.kind == "exchange" or quote.exchange is not None:
            ex = (
                msgspec.structs.replace(quote.exchange, back=[], lay=[])
                if quote.exchange is not None
                else None
            )
            return msgspec.structs.replace(
                quote, state="settled", confirmation="unconfirmed", exchange=ex
            )
        if quote.price is not None:
            return msgspec.structs.replace(
                quote,
                state="settled",
                confirmation="unconfirmed",
                price=None,
                last_price=quote.price,
            )
        return msgspec.structs.replace(quote, state="settled", confirmation="unconfirmed")
    return quote


def _patch_event(event: Event, patch: StreamEvent) -> Event | None:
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
    if row.enrichment is None and existing.enrichment is not None:
        row = msgspec.structs.replace(row, enrichment=existing.enrichment)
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
    if (
        existing.book is not None
        and existing.book.first_full is not None
        and row.book is not None
        and row.book.first_full is None
    ):
        row = msgspec.structs.replace(
            row,
            book=msgspec.structs.replace(row.book, first_full=existing.book.first_full),
        )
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
    ) -> tuple[dict[OddsKey, int], dict[_BucketKey, list[OddsKey]]]:
        items = self.odds
        primary: dict[OddsKey, int] = {}
        by_em: dict[_BucketKey, list[OddsKey]] = {}
        for i, item in enumerate(items):
            key = item.natural_key
            primary[key] = i
            bucket_key = (item.event_id, item.selection, item.market)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [key]
            else:
                bucket.append(key)
        d = _cache(self)
        d["odds"] = primary
        d["_odds_by_em"] = by_em
        d["_odds_list"] = items
        d["_odds_len"] = len(items)
        d["_odds_first"] = items[0].natural_key if items else None
        d["_odds_last"] = items[-1].natural_key if items else None
        return primary, by_em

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

    def _odds_indexes(self) -> tuple[dict[OddsKey, int], dict[_BucketKey, list[OddsKey]]]:
        items = self.odds
        d = _cache(self)
        primary: dict[OddsKey, int] | None = d.get("odds")
        if (
            primary is None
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
        return primary, d["_odds_by_em"]

    def _bucket_quotes_for(self, event_id: str, selection: str, market: MarketKey) -> list[Odds]:
        items = self.odds
        primary, by_em = self._odds_indexes()
        bucket = by_em.get((event_id, selection, market))
        if not bucket:
            return []
        n = len(items)
        out: list[Odds] = []
        for key in bucket:
            pos = primary.get(key)
            if pos is None or pos >= n:
                primary, by_em = self._rebuild_odds_indexes()
                bucket = by_em.get((event_id, selection, market))
                return [items[primary[k]] for k in bucket] if bucket else []
            quote = items[pos]
            if quote.natural_key != key:
                primary, by_em = self._rebuild_odds_indexes()
                bucket = by_em.get((event_id, selection, market))
                return [items[primary[k]] for k in bucket] if bucket else []
            out.append(quote)
        return out

    def _upsert_odds_row(self, row: Odds) -> bool:
        items = self.odds
        d = _cache(self)
        tombstone_revs: dict[OddsKey, str] = d.setdefault("_tombstone_revs", {})
        key = row.natural_key
        primary: dict[OddsKey, int] | None = d.get("odds")
        if primary is not None and d.get("_odds_list") is items:
            pos = primary.get(key)
            if pos is not None and pos < len(items) and items[pos].natural_key == key:
                old = items[pos]
                if _is_stale_rev(row.rev, old.rev):
                    return False
                if row.state != "withdrawn":
                    if old == row:
                        return False
                    items[pos] = row
                    tombstone_revs.pop(key, None)
                    return True
        primary, by_em = self._odds_indexes()
        pos = primary.get(key)
        if pos is not None and (pos >= len(items) or items[pos].natural_key != key):
            primary, by_em = self._rebuild_odds_indexes()
            pos = primary.get(key)

        if row.state == "withdrawn":
            if pos is None:
                tomb_rev = tombstone_revs.get(key)
                if row.rev and not _is_stale_rev(row.rev, tomb_rev):
                    tombstone_revs[key] = row.rev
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
            if row.rev:
                tombstone_revs[key] = row.rev
            self._stamp_odds_meta(items)
            return True

        if pos is None:
            tomb_rev = tombstone_revs.get(key)
            if _is_stale_rev(row.rev, tomb_rev):
                return False
            primary[key] = len(items)
            items.append(row)
            bucket_key = (row.event_id, row.selection, row.market)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [key]
            else:
                bucket.append(key)
            tombstone_revs.pop(key, None)
            self._stamp_odds_meta(items)
            return True

        old = items[pos]
        if _is_stale_rev(row.rev, old.rev):
            return False
        if old == row:
            return False
        items[pos] = row
        tombstone_revs.pop(key, None)
        self._stamp_odds_meta(items)
        return True

    def _fold_odds_for_event(self, event: Event) -> bool:
        changed = False
        items = self.odds
        for i, quote in enumerate(items):
            if quote.event_id != event.id:
                continue
            folded = _fold_quote_for_event(quote, event)
            if folded != quote:
                items[i] = folded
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
    entrant: list[str] = []
    start_from: str | None = None
    start_to: str | None = None
    depth: OddsDepth | None = None
    frames: list[str] = []
    url: str | None = None

    def __post_init__(self) -> None:
        if not self.cursor.strip():
            raise ValueError("stream.cursor must be non-empty")

    @classmethod
    def from_json(cls, value: bytes | str) -> Self:
        """Restore a continuation persisted with :meth:`to_json`."""
        return msgspec.json.decode(value, type=cls)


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

    def quotes(
        self,
        event: Event | str,
        selection: Entrant | str | None = None,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> list[Odds]:
        """Available, confirmed, domain-aware quotes for one event in this scope."""
        event_id = event.id if isinstance(event, Event) else event
        ev = event if isinstance(event, Event) else self._event_by_id(event_id)
        sel = selection.id if isinstance(selection, Entrant) else selection
        candidates = self._bucket_quotes_for(event_id, sel, market) if sel else self.odds
        out: list[Odds] = []
        for quote in candidates:
            if quote.event_id != event_id:
                continue
            if not sel and quote.market != market:
                continue
            if source and quote.source_id != source:
                continue
            if ev is not None:
                if not _is_tradable_quote(quote, ev):
                    continue
            else:
                if quote.state != "available" or quote.confirmation not in (None, "confirmed"):
                    continue
                if quote.kind == "exchange":
                    if quote.best_back is None and quote.best_lay is None:
                        continue
                elif quote.price is None:
                    continue
            out.append(quote)
        return out

    def apply(self, frame: StreamFrame) -> bool:
        """Merge one live frame into this scope snapshot. Returns True if anything changed."""
        if isinstance(frame, OddsFrame):
            return self._upsert_odds_row(frame.data)
        if isinstance(frame, OddsSetFrame):
            changed = False
            for row in frame.data.items:
                changed = self._upsert_odds_row(row) or changed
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
            updated = _patch_event(items[pos], patch)
            if updated is None:
                return False
            items[pos] = updated
            self._fold_odds_for_event(updated)
            return True
        return False

    def to_records(self) -> list[dict[str, Any]]:
        return to_records(self.odds)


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

    def quotes(
        self,
        entrant: Entrant | str | None = None,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> list[Odds]:
        """Available, confirmed, domain-aware quotes.

        `entrant` accepts an `Entrant`, a racing `entrant_id`, or a sports
        `outcome_key`. Respects `event.status`: on racing events, `in_progress`
        excludes fixed/tote quotes while keeping exchange quotes live; on sports
        events, `in_progress` keeps all available quotes live; `closed`,
        `interim`, `final`, `abandoned`, `cancelled`, and `unknown` exclude all
        quotes.

        For an age-bounded comparison use `client.events.summary(event_id)`.
        """
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        candidates = (
            self._bucket_quotes_for(self.event.id, selection, market) if selection else self.odds
        )
        out: list[Odds] = []
        for quote in candidates:
            if not selection and quote.market != market:
                continue
            if source and quote.source_id != source:
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            out.append(quote)
        return out

    def best_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        best: float | None = None
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _is_tradable_quote(quote, self.event):
                continue
            price = _tradable_price(quote)
            if price is not None and (best is None or price > best):
                best = price
        return best

    def lowest_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        lowest: float | None = None
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if not _is_tradable_quote(quote, self.event):
                continue
            price = _tradable_price(quote)
            if price is not None and (lowest is None or price < lowest):
                lowest = price
        return lowest

    def price(
        self, entrant: Entrant | str, source: str, *, market: MarketKey = "win"
    ) -> float | None:
        selection = entrant.id if isinstance(entrant, Entrant) else entrant
        for quote in self._bucket_quotes_for(self.event.id, selection, market):
            if quote.source_id != source:
                continue
            if not _is_tradable_quote(quote, self.event):
                continue
            return _tradable_price(quote)
        return None

    def apply(self, frame: StreamFrame) -> bool:
        """Merge one live frame into this card. Returns True if it changed anything.

        - `OddsFrame` / `OddsSetFrame`: upserted by natural 4-tuple key with
          monotonic `rev` fencing (`frame.rev <= current.rev` ignored);
          `withdrawn` tombstones remove the quote.
        - `CoverageFrame`: upserted by `(event_id, market, source_id)` with
          monotonic `rev` fencing and once-only `book.first_full` preservation.
        - `MarketFrame`: upserted by `(event_id, market)`.
        - `EntrantFrame`: upserted by `id`, preserving `enrichment`.
        - `EventFrame`: updates `status`, `scheduled_start_at`, `actual_start_at`,
          `result`, `updated_at`, and folds held quote states according to event
          domain (`racing` vs `fixture`).
        """
        if isinstance(frame, OddsFrame):
            return frame.data.event_id == self.event.id and self._upsert_odds_row(frame.data)
        if isinstance(frame, OddsSetFrame):
            changed = False
            for row in frame.data.items:
                if row.event_id == self.event.id:
                    changed = self._upsert_odds_row(row) or changed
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
            updated = _patch_event(self.event, patch)
            if updated is None:
                return False
            self.event = updated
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
