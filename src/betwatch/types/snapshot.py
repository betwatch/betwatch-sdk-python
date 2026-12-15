from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any, Self

import msgspec

from .common import Model, to_records
from .coverage import Coverage
from .entrant import Entrant
from .enums import MarketKey, SourceKind
from .event import Event
from .odds import Odds
from .source import Source
from .stream import (
    CoverageFrame,
    EntrantFrame,
    EventFrame,
    OddsFrame,
    OddsSetFrame,
    StreamFrame,
)


def _key(item: Any, attr: str) -> Any:
    if attr == "coverage":
        return (item.key, item.places_paid, item.source_id)
    return item.id


def _upsert(owner: Any, attr: str, row: Any, key: Any) -> bool:
    """Replace the item with `key` in `owner.<attr>`, or append it.

    The position index lives in the instance `__dict__`, outside the wire
    fields, and is rebuilt whenever the list was changed behind its back.
    """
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
    if pos is None:
        index[key] = len(items)
        items.append(row)
        return True
    if items[pos] == row:
        return False
    items[pos] = row
    return True


def _cache(owner: Any) -> dict[str, Any]:
    return owner.__dict__


class StreamContinuation(Model):
    """Exact server-issued scope for following a REST snapshot.

    Carries the cursor *and* the filters that produced it. Filters are part of
    a cursor's identity, so `client.follow()` replays these rather than asking
    the caller to restate them — restating them is how they drift and how you
    earn a `cursor_scope_changed`.

    An event snapshot scopes by `event`; a scope snapshot may scope by `sport`,
    `country`, `meeting` or `venue` instead, so no single filter is guaranteed.

    `frames` is an SDK-persisted frame selection (e.g. `["event", "entrant"]`)
    when the stream subscribed to a subset of data frames. Because the cursor
    advances past skipped frames, resuming with a wider frame set requires a
    fresh snapshot.

    `url` is the `/v2/stream` path and query that follows this snapshot, with
    `cursor` and `snapshot=none` already set — for a client that is not this
    SDK, or one appending stream-only options such as `frames` or `compress`.
    `client.follow()` sends the same request. It is None only on a
    continuation built by hand.
    """

    cursor: str
    event: list[str] = []
    source: list[str] = []
    sport: list[str] = []
    country: list[str] = []
    meeting: list[str] = []
    venue: list[str] = []
    key: list[str] = []
    entrant: list[str] = []
    start_from: str | None = None
    start_to: str | None = None
    frames: list[str] = []
    url: str | None = None

    def __post_init__(self) -> None:
        if not self.cursor.strip():
            raise ValueError("stream.cursor must be non-empty")

    @classmethod
    def from_json(cls, value: bytes | str) -> Self:
        """Restore a continuation persisted with :meth:`to_json`."""
        return msgspec.json.decode(value, type=cls)


class ScopeSnapshot(Model):
    """One page of current state for a filter scope, plus the stream handoff.

    How to start anything broader than a single race:

    ```python
    scope = RacingScope(sport="thoroughbred", country="au")
    snap = client.snapshot(scope)
    with client.follow(snap) as live:
        ...
    ```

    Every page returns the same `stream.cursor`, captured before the first page
    was read, so paging to the end and then following cannot miss a change to a
    race read earlier. Follow from any page.
    """

    stream: StreamContinuation
    events: list[Event] = []
    entrants: list[Entrant] = []
    odds: list[Odds] = []
    coverage: list[Coverage] = []
    next: str | None = None
    previous: str | None = None

    def __iter__(self) -> Iterator[Event]:
        return iter(self.events)

    def __len__(self) -> int:
        return len(self.events)

    def to_records(self) -> list[dict[str, Any]]:
        return to_records(self.odds)


class PriceSummary(Model):
    key: MarketKey
    source_kind: SourceKind
    best: float
    median: float
    source_count: int
    latest_checked_at: datetime
    oldest_checked_at: datetime
    places_paid: int | None = None
    best_sources: list[Source] = []


class RunnerPrices(Model):
    entrant_id: str
    name: str
    number: int
    prices: list[PriceSummary] = []


class EventSnapshot(Model, dict=True, gc=True):
    """One event's full card or compact summary.

    Only cards with `stream` can be passed to `client.follow()`. Keep an ordinary
    full snapshot current by applying live frames to it:

    ```python
    card = client.events.snapshot(event_id)
    with client.follow(card) as live:
        for frame in live:
            if card.apply(frame):
                print(card.best_price(card.entrants[0]))
    ```
    """

    event: Event
    stream: StreamContinuation | None = None
    entrants: list[Entrant] = []
    odds: list[Odds] = []
    coverage: list[Coverage] = []
    summary: list[RunnerPrices] = []
    max_age: int | None = None

    def invalidate_indexes(self) -> None:
        """Clear cached lookup indexes after direct mutation of `odds`/`entrants`/`coverage`."""
        _cache(self).clear()

    def _rebuild_odds_indexes(
        self,
    ) -> tuple[dict[str, int], dict[tuple[str | None, str], list[str]]]:
        items = self.odds
        primary: dict[str, int] = {}
        by_em: dict[tuple[str | None, str], list[str]] = {}
        for i, item in enumerate(items):
            oid = item.id
            primary[oid] = i
            bucket_key = (item.entrant_id, item.key)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [oid]
            else:
                bucket.append(oid)
        d = _cache(self)
        d["odds"] = primary
        d["_odds_by_em"] = by_em
        d["_odds_list"] = items
        d["_odds_len"] = len(items)
        d["_odds_first"] = items[0].id if items else None
        d["_odds_last"] = items[-1].id if items else None
        return primary, by_em

    def _stamp_odds_meta(self, items: list[Odds]) -> None:
        d = _cache(self)
        d["_odds_list"] = items
        d["_odds_len"] = len(items)
        if items:
            d["_odds_first"] = items[0].id
            d["_odds_last"] = items[-1].id
        else:
            d["_odds_first"] = None
            d["_odds_last"] = None

    def _odds_indexes(self) -> tuple[dict[str, int], dict[tuple[str | None, str], list[str]]]:
        items = self.odds
        d = _cache(self)
        primary: dict[str, int] | None = d.get("odds")
        if (
            primary is None
            or d.get("_odds_list") is not items
            or d.get("_odds_len") != len(items)
            or (
                items
                and (d.get("_odds_first") != items[0].id or d.get("_odds_last") != items[-1].id)
            )
        ):
            return self._rebuild_odds_indexes()
        return primary, d["_odds_by_em"]

    def _bucket_quotes(self, entrant_id: str, market: MarketKey) -> list[Odds]:
        items = self.odds
        primary, by_em = self._odds_indexes()
        bucket = by_em.get((entrant_id, market))
        if not bucket:
            return []
        n = len(items)
        out: list[Odds] = []
        for oid in bucket:
            pos = primary.get(oid)
            if pos is None or pos >= n:
                primary, by_em = self._rebuild_odds_indexes()
                bucket = by_em.get((entrant_id, market))
                return [items[primary[k]] for k in bucket] if bucket else []
            quote = items[pos]
            if quote.id != oid or quote.entrant_id != entrant_id or quote.key != market:
                primary, by_em = self._rebuild_odds_indexes()
                bucket = by_em.get((entrant_id, market))
                return [items[primary[k]] for k in bucket] if bucket else []
            out.append(quote)
        return out

    def quotes(
        self,
        entrant: Entrant | str | None = None,
        *,
        market: MarketKey = "win",
        source: str | None = None,
    ) -> list[Odds]:
        """Available, confirmed quotes. Legacy responses without confirmation remain usable.

        For an age-bounded comparison use events.snapshot(view="summary").
        Stream clocks are not heartbeats, so do not infer check age from ticks.
        """
        entrant_id = entrant.id if isinstance(entrant, Entrant) else entrant
        candidates = self._bucket_quotes(entrant_id, market) if entrant_id else self.odds
        out: list[Odds] = []
        for quote in candidates:
            if quote.state != "available" or quote.confirmation not in (None, "confirmed"):
                continue
            if quote.price is None:
                continue
            if not entrant_id and quote.key != market:
                continue
            if source and quote.source.id != source:
                continue
            out.append(quote)
        return out

    def best_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        entrant_id = entrant.id if isinstance(entrant, Entrant) else entrant
        best: float | None = None
        for quote in self._bucket_quotes(entrant_id, market):
            price = quote.price
            if (
                price is not None
                and quote.state == "available"
                and quote.confirmation in (None, "confirmed")
                and (best is None or price > best)
            ):
                best = price
        return best

    def lowest_price(self, entrant: Entrant | str, *, market: MarketKey = "win") -> float | None:
        entrant_id = entrant.id if isinstance(entrant, Entrant) else entrant
        lowest: float | None = None
        for quote in self._bucket_quotes(entrant_id, market):
            price = quote.price
            if (
                price is not None
                and quote.state == "available"
                and quote.confirmation in (None, "confirmed")
                and (lowest is None or price < lowest)
            ):
                lowest = price
        return lowest

    def price(
        self, entrant: Entrant | str, source: str, *, market: MarketKey = "win"
    ) -> float | None:
        entrant_id = entrant.id if isinstance(entrant, Entrant) else entrant
        items = self.odds
        primary, by_em = self._odds_indexes()
        bucket = by_em.get((entrant_id, market))
        if not bucket:
            return None
        n = len(items)
        for oid in bucket:
            pos = primary.get(oid)
            if pos is None or pos >= n:
                break
            quote = items[pos]
            if quote.id != oid or quote.entrant_id != entrant_id or quote.key != market:
                break
            if (
                quote.source.id == source
                and quote.price is not None
                and quote.state == "available"
                and quote.confirmation in (None, "confirmed")
            ):
                return quote.price
        else:
            return None
        # Stale index detected during scan; rebuild once and search cleanly.
        primary, by_em = self._rebuild_odds_indexes()
        bucket = by_em.get((entrant_id, market))
        if not bucket:
            return None
        for oid in bucket:
            quote = items[primary[oid]]
            if (
                quote.source.id == source
                and quote.price is not None
                and quote.state == "available"
                and quote.confirmation in (None, "confirmed")
            ):
                return quote.price
        return None

    def apply(self, frame: StreamFrame) -> bool:
        """Merge one live frame into this card. Returns True if it changed anything.

        Odds, entrants and coverage are upserted by identity (withdrawn odds are
        removed as tombstones); an `event` frame updates status, times, and
        result. Frames for another event, control frames and frames this SDK
        does not model are ignored. Each upsert is O(1).
        """
        if isinstance(frame, OddsFrame):
            return self._upsert_odds(frame.data)
        if isinstance(frame, OddsSetFrame):
            changed = False
            for row in frame.data.items:
                changed = self._upsert_odds(row) or changed
            return changed
        if isinstance(frame, EntrantFrame):
            row = frame.data
            return row.event_id == self.event.id and _upsert(self, "entrants", row, row.id)
        if isinstance(frame, CoverageFrame):
            row = frame.data
            key = (row.key, row.places_paid, row.source_id)
            return row.event_id == self.event.id and _upsert(self, "coverage", row, key)
        if isinstance(frame, EventFrame):
            patch = frame.data
            if patch.id != self.event.id:
                return False
            updates: dict[str, Any] = {}
            if patch.status != self.event.status:
                updates["status"] = patch.status
            if patch.start_at is not None and patch.start_at != self.event.start_at:
                updates["start_at"] = patch.start_at
            if patch.updated_at is not None and patch.updated_at != self.event.updated_at:
                updates["updated_at"] = patch.updated_at
            if patch.result is not None and patch.result != self.event.result:
                updates["result"] = patch.result
            if not updates:
                return False
            self.event = msgspec.structs.replace(self.event, **updates)
            return True
        return False

    def _upsert_odds(self, row: Odds) -> bool:
        if row.event_id != self.event.id:
            return False
        items = self.odds
        d = _cache(self)
        primary: dict[str, int] | None = d.get("odds")
        oid = row.id
        if primary is not None and d.get("_odds_list") is items:
            pos = primary.get(oid)
            if pos is not None and pos < len(items) and items[pos].id == oid:
                if row.state != "withdrawn":
                    old = items[pos]
                    if old == row:
                        return False
                    items[pos] = row
                    if old.entrant_id != row.entrant_id or old.key != row.key:
                        by_em = d["_odds_by_em"]
                        old_bucket = by_em.get((old.entrant_id, old.key))
                        if old_bucket is not None:
                            try:
                                old_bucket.remove(oid)
                            except ValueError:
                                pass
                            if not old_bucket:
                                del by_em[(old.entrant_id, old.key)]
                        new_key = (row.entrant_id, row.key)
                        new_bucket = by_em.get(new_key)
                        if new_bucket is None:
                            by_em[new_key] = [oid]
                        else:
                            new_bucket.append(oid)
                    return True
        primary, by_em = self._odds_indexes()
        pos = primary.get(oid)
        if pos is not None and (pos >= len(items) or items[pos].id != oid):
            primary, by_em = self._rebuild_odds_indexes()
            pos = primary.get(oid)

        if row.state == "withdrawn":
            if pos is None:
                return False
            old = items[pos]
            last = items.pop()
            if pos < len(items):
                items[pos] = last
                primary[last.id] = pos
            del primary[oid]
            old_bucket = by_em.get((old.entrant_id, old.key))
            if old_bucket is not None:
                try:
                    old_bucket.remove(oid)
                except ValueError:
                    pass
                if not old_bucket:
                    del by_em[(old.entrant_id, old.key)]
            self._stamp_odds_meta(items)
            return True

        if pos is None:
            primary[oid] = len(items)
            items.append(row)
            bucket_key = (row.entrant_id, row.key)
            bucket = by_em.get(bucket_key)
            if bucket is None:
                by_em[bucket_key] = [oid]
            else:
                bucket.append(oid)
            self._stamp_odds_meta(items)
            return True

        old = items[pos]
        if old == row:
            return False
        items[pos] = row
        if old.entrant_id != row.entrant_id or old.key != row.key:
            old_bucket = by_em.get((old.entrant_id, old.key))
            if old_bucket is not None:
                try:
                    old_bucket.remove(oid)
                except ValueError:
                    pass
                if not old_bucket:
                    del by_em[(old.entrant_id, old.key)]
            new_key = (row.entrant_id, row.key)
            new_bucket = by_em.get(new_key)
            if new_bucket is None:
                by_em[new_key] = [oid]
            else:
                new_bucket.append(oid)
        self._stamp_odds_meta(items)
        return True

    def to_records(self) -> list[dict[str, Any]]:
        """One row per current odds quote, denormalized for a DataFrame."""
        if not self.odds:
            return []
        names = {entrant.id: entrant.name for entrant in self.entrants}
        rows: list[dict[str, Any]] = msgspec.to_builtins(self.odds)
        event_name = self.event.name
        start_at = msgspec.to_builtins(self.event.start_at)
        for quote, row in zip(self.odds, rows, strict=True):
            row["eventName"] = event_name
            row["startAt"] = start_at
            row["entrantName"] = names.get(quote.entrant_id or "")
        return rows
