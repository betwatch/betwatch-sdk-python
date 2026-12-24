from __future__ import annotations

from .common import Model
from .enums import MarketState, MarketSubjectKind, MarketSubjectSide


class MarketSubject(Model):
    """Team or player subject for a sports team/player prop market."""

    kind: MarketSubjectKind
    key: str
    name: str
    side: MarketSubjectSide | None = None
    competitor_id: str | None = None


class MarketOutcome(Model):
    """One selectable outcome on a canonical sports market."""

    key: str
    label: str
    side: str | None = None
    line: float | None = None
    competitor_id: str | None = None


class Market(Model):
    """One canonical, source-independent betting market on an event.

    Racing snapshots carry lightweight entries (`"win"`, `"place"`) omitting
    `outcomes` (runners live in `entrants`). Sports snapshots carry full
    canonical market specs and `outcomes`.
    """

    event_id: str
    market: str
    kind: str
    state: MarketState
    period: str | None = None
    group: str | None = None
    label: str | None = None
    line: float | None = None
    stat: str | None = None
    subject: MarketSubject | None = None
    main: bool = False
    main_line: bool = False
    places_paid: int | None = None
    outcomes: list[MarketOutcome] = []

    @property
    def natural_key(self) -> tuple[str, str]:
        return (self.event_id, self.market)
