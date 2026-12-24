from __future__ import annotations

from datetime import datetime

from .common import Model, Money
from .coverage import Coverage
from .enums import (
    LIVE_EVENT_STATUSES,
    RACING_SPORTS,
    DividendPool,
    EventStatus,
    ParticipantModel,
    ResultState,
    Sport,
    Surface,
)
from .page import Page


class Dividend(Model):
    pool: DividendPool
    amount_cents: int
    currency: str
    source_id: str
    entrant_ids: list[str] = []
    observed_at: datetime | None = None


class ResultEntrant(Model):
    id: str
    number: int
    name: str | None = None
    starting_price: float | None = None


class ResultPosition(Model):
    place: int
    entrant_ids: list[str] = []
    entrants: list[ResultEntrant] = []


class EventResult(Model):
    state: ResultState
    positions: list[ResultPosition] = []
    field_size: int | None = None
    positions_reported: int | None = None
    completeness: str = "unknown"
    changed_at: datetime | None = None
    updated_at: datetime | None = None


class EventRacing(Model):
    """Core race metadata (populated on racing events)."""

    race_number: int = 0
    distance_meters: int | None = None
    track_condition: str | None = None
    rail_position: str | None = None
    weather: str | None = None
    class_conditions: str | None = None


class EventEnrichment(Model):
    """Static race enrichment attached only with `include="enrichment"` on REST."""

    race_class: str | None = None
    surface: Surface | None = None
    places_paid: int | None = None
    prize_money: Money | None = None
    dividends: list[Dividend] = []


class CompetitionRef(Model):
    """Competition metadata for a sports fixture."""

    id: str
    key: str
    name: str
    region: str | None = None


class EventFixture(Model):
    """Fixture metadata (populated on sports events)."""

    participant_model: ParticipantModel
    competition: CompetitionRef
    home_id: str | None = None
    away_id: str | None = None
    competitor_ids: list[str] = []


class EventLink(Model):
    source_id: str
    url: str | None = None
    native_ids: list[str] = []


class Event(Model):
    id: str
    sport: Sport
    name: str
    scheduled_start_at: datetime
    status: EventStatus
    actual_start_at: datetime | None = None
    venue_id: str | None = None
    meeting_id: str | None = None
    racing: EventRacing | None = None
    fixture: EventFixture | None = None
    enrichment: EventEnrichment | None = None
    result: EventResult | None = None
    coverage: list[Coverage] | None = None
    updated_at: datetime | None = None
    links: list[EventLink] = []

    @property
    def is_open(self) -> bool:
        """Still a live card — not final, abandoned, cancelled, postponed, or unknown."""
        return self.status in LIVE_EVENT_STATUSES

    @property
    def is_final(self) -> bool:
        return self.status == "final"

    @property
    def is_racing(self) -> bool:
        """True for racing events; False for sports fixtures."""
        if self.racing is not None:
            return True
        if self.fixture is not None:
            return False
        return self.sport in RACING_SPORTS

    def has_status(self, status: EventStatus) -> bool:
        """Typed compare. `event.has_status("resulted")` is a type error."""
        return self.status == status


class EventPage(Page[Event]):
    items: list[Event] = []

    @property
    def open(self) -> list[Event]:
        return [event for event in self.items if event.is_open]

    @property
    def next_open(self) -> Event | None:
        return next((event for event in self.items if event.is_open), None)
