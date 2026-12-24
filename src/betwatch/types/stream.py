from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from typing import Any, Literal, TypeVar, cast

import msgspec

from .._compat import unknown_value_coercer
from .common import Model
from .coverage import Coverage
from .entrant import Entrant
from .enums import EventStatus, MarketKey, ResyncReason
from .event import EventResult
from .market import Market
from .odds import Odds

_T = TypeVar("_T")


class StreamEvent(Model):
    """Lightweight event payload on the live stream (not the full REST Event)."""

    id: str
    status: EventStatus
    scheduled_start_at: datetime | None = None
    actual_start_at: datetime | None = None
    result: EventResult | None = None
    updated_at: datetime | None = None


class StreamCursor(Model):
    cursor: str


class StreamResync(Model):
    reason: ResyncReason
    resync_token: str | None = None


class StreamError(Model):
    code: str
    detail: str
    trace_id: str | None = None


class ReadyFrame(Model):
    data: StreamCursor
    cursor: str
    type: Literal["ready"] = "ready"


class SyncFrame(Model):
    data: StreamCursor
    cursor: str
    type: Literal["sync"] = "sync"


class EventFrame(Model):
    data: StreamEvent
    cursor: str | None = None
    type: Literal["event"] = "event"


class MarketFrame(Model):
    data: Market
    cursor: str | None = None
    type: Literal["market"] = "market"


class EntrantFrame(Model):
    data: Entrant
    cursor: str | None = None
    type: Literal["entrant"] = "entrant"


class OddsFrame(Model):
    data: Odds
    cursor: str | None = None
    type: Literal["odds"] = "odds"


class OddsSet(Model):
    """Snapshot-only coalesced odds for one market. Each item is a live Odds row."""

    event_id: str
    market: MarketKey
    places_paid: int | None = None
    items: list[Odds] = []


class OddsSetFrame(Model):
    data: OddsSet
    cursor: str | None = None
    type: Literal["odds_set"] = "odds_set"


class CoverageFrame(Model):
    data: Coverage
    cursor: str | None = None
    type: Literal["coverage"] = "coverage"


class UnknownFrame(Model):
    """Forward-compatible frame the SDK does not yet type."""

    cursor: str | None = None
    type: Literal["unknown"] = "unknown"
    data: Any = None
    name: str = "unknown"


StreamFrame = (
    ReadyFrame
    | SyncFrame
    | EventFrame
    | MarketFrame
    | EntrantFrame
    | OddsFrame
    | OddsSetFrame
    | CoverageFrame
    | UnknownFrame
)


_ODDS_DECODER = msgspec.json.Decoder(Odds)
_COVERAGE_DECODER = msgspec.json.Decoder(Coverage)
_MARKET_DECODER = msgspec.json.Decoder(Market)
_ENTRANT_DECODER = msgspec.json.Decoder(Entrant)
_EVENT_DECODER = msgspec.json.Decoder(StreamEvent)
_ODDS_SET_DECODER = msgspec.json.Decoder(OddsSet)
_CURSOR_DECODER = msgspec.json.Decoder(StreamCursor)


def _decode_fast(decoder: msgspec.json.Decoder[_T], raw: bytes, model: type[_T]) -> _T:
    try:
        return decoder.decode(raw)
    except msgspec.ValidationError:
        coerce = unknown_value_coercer(model)
        if coerce is None:
            raise
        return msgspec.convert(coerce(msgspec.json.decode(raw)), type=model)


def frame_for_event(event: str, cursor: str | None, payload: bytes) -> StreamFrame:
    """Decode one data frame. Unknown vocabulary values become `"unknown"`, the
    same forward-compat rule as REST: a newer value must not kill a live stream.
    """
    raw = payload or b"{}"
    if event == "odds":
        return OddsFrame(data=_decode_fast(_ODDS_DECODER, raw, Odds), cursor=cursor)
    if event == "coverage":
        return CoverageFrame(data=_decode_fast(_COVERAGE_DECODER, raw, Coverage), cursor=cursor)
    if event == "market":
        return MarketFrame(data=_decode_fast(_MARKET_DECODER, raw, Market), cursor=cursor)
    if event == "entrant":
        return EntrantFrame(data=_decode_fast(_ENTRANT_DECODER, raw, Entrant), cursor=cursor)
    if event == "event":
        return EventFrame(data=_decode_fast(_EVENT_DECODER, raw, StreamEvent), cursor=cursor)
    if event == "odds_set":
        return OddsSetFrame(data=_decode_fast(_ODDS_SET_DECODER, raw, OddsSet), cursor=cursor)
    if event == "ready":
        return ReadyFrame(
            data=_decode_fast(_CURSOR_DECODER, raw, StreamCursor), cursor=cursor or ""
        )
    if event == "sync":
        return SyncFrame(data=_decode_fast(_CURSOR_DECODER, raw, StreamCursor), cursor=cursor or "")
    return UnknownFrame(
        data=msgspec.json.decode(payload) if payload else None, cursor=cursor, name=event
    )


def iter_odds(frame: StreamFrame) -> Iterator[Odds]:
    """Yield live-shaped Odds rows from a singleton tick or a snapshot set."""
    if isinstance(frame, OddsFrame):
        yield frame.data
    elif isinstance(frame, OddsSetFrame):
        yield from frame.data.items


def frame_name(frame: StreamFrame) -> str:
    if isinstance(frame, UnknownFrame):
        return frame.name
    return cast(str, frame.type)
