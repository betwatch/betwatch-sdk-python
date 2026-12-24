"""Typed caller-owned filters for a snapshot and its live stream."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import TypeVar, cast

from .common import format_time
from .enums import RequestMarket, RequestSport

_T = TypeVar("_T", bound=str)


def _many(value: _T | Sequence[_T] | None, *, name: str) -> tuple[_T, ...]:
    if value is None:
        return ()
    values = (cast(_T, value),) if isinstance(value, str) else tuple(value)
    if any("," in item for item in values):
        raise ValueError(f"{name} values must not contain commas")
    return values


@dataclass(frozen=True, slots=True, init=False)
class RacingScope:
    """Immutable filters shared by ``/events/snapshot`` and ``/stream``.

    A scope is caller intent, while ``StreamContinuation`` is the exact
    server-issued position used to resume it. The constructor accepts one value
    or a sequence, then stores tuples so a scope cannot change mid-flight.
    """

    sport: tuple[RequestSport, ...]
    country: tuple[str, ...]
    competition: tuple[str, ...]
    meeting: tuple[str, ...]
    event: tuple[str, ...]
    venue: tuple[str, ...]
    market: tuple[RequestMarket, ...]
    outcome: tuple[str, ...]
    market_kind: tuple[str, ...]
    main_only: bool
    entrant: tuple[str, ...]
    source: tuple[str, ...]
    start_from: str | None
    start_to: str | None

    def __init__(
        self,
        *,
        sport: RequestSport | Sequence[RequestSport] | None = None,
        country: str | Sequence[str] | None = None,
        competition: str | Sequence[str] | None = None,
        meeting: str | Sequence[str] | None = None,
        event: str | Sequence[str] | None = None,
        venue: str | Sequence[str] | None = None,
        market: RequestMarket | Sequence[RequestMarket] | None = None,
        outcome: str | Sequence[str] | None = None,
        market_kind: str | Sequence[str] | None = None,
        main_only: bool = False,
        entrant: str | Sequence[str] | None = None,
        source: str | Sequence[str] | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
    ) -> None:
        object.__setattr__(self, "sport", _many(sport, name="sport"))
        object.__setattr__(self, "country", _many(country, name="country"))
        object.__setattr__(self, "competition", _many(competition, name="competition"))
        object.__setattr__(self, "meeting", _many(meeting, name="meeting"))
        object.__setattr__(self, "event", _many(event, name="event"))
        object.__setattr__(self, "venue", _many(venue, name="venue"))
        object.__setattr__(self, "market", _many(market, name="market"))
        object.__setattr__(self, "outcome", _many(outcome, name="outcome"))
        object.__setattr__(self, "market_kind", _many(market_kind, name="market_kind"))
        object.__setattr__(self, "main_only", bool(main_only))
        object.__setattr__(self, "entrant", _many(entrant, name="entrant"))
        object.__setattr__(self, "source", _many(source, name="source"))
        object.__setattr__(self, "start_from", format_time(start_from, name="start_from"))
        object.__setattr__(self, "start_to", format_time(start_to, name="start_to"))

    def _stream_filters(self) -> dict[str, tuple[str, ...] | str | bool | None]:
        return {
            "sport": self.sport,
            "country": self.country,
            "competition": self.competition,
            "meeting": self.meeting,
            "event": self.event,
            "venue": self.venue,
            "market": self.market,
            "outcome": self.outcome,
            "marketKind": self.market_kind,
            "mainOnly": True if self.main_only else None,
            "entrant": self.entrant,
            "source": self.source,
            "startFrom": self.start_from,
            "startTo": self.start_to,
        }

    @classmethod
    def _from_continuation(
        cls,
        *,
        sport: Sequence[str],
        country: Sequence[str],
        competition: Sequence[str] = (),
        meeting: Sequence[str],
        event: Sequence[str],
        venue: Sequence[str],
        market: Sequence[str],
        outcome: Sequence[str] = (),
        market_kind: Sequence[str] = (),
        main_only: bool = False,
        entrant: Sequence[str],
        source: Sequence[str],
        start_from: str | None,
        start_to: str | None,
    ) -> RacingScope:
        """Replay server values verbatim, including values newer than this SDK."""
        return cls(
            sport=sport,
            country=country,
            competition=competition,
            meeting=meeting,
            event=event,
            venue=venue,
            market=market,
            outcome=outcome,
            market_kind=market_kind,
            main_only=main_only,
            entrant=entrant,
            source=source,
            start_from=start_from,
            start_to=start_to,
        )
