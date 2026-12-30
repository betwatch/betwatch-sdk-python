from __future__ import annotations

from datetime import datetime

from .common import Model
from .enums import Sport
from .page import Page
from .summary import UnavailablePrices


class RecentStart(Model):
    """One past run in the fields a form line needs. None means unknown.

    `client.competitors.form()` has the rest.
    """

    date: str
    """Venue-local, YYYY-MM-DD."""
    venue: str | None = None
    distance_meters: int | None = None
    finish: int | None = None
    field_size: int | None = None
    winning_margin: float | None = None
    """Lengths to second when it won, otherwise to the winner."""
    run_time: float | None = None
    first_split: float | None = None
    starting_price: float | None = None
    reported: bool = False
    """A bookmaker's form guide is the only source."""


class RankedRunner(Model):
    rank: int
    """1 is the favourite. Tied runners share a rank."""
    number: int
    name: str
    entrant_id: str
    competitor_id: str
    price: float
    """Median fixed win price across sources."""
    best: float
    best_source_ids: list[str]
    """At most three."""
    source_count: int
    checked_at: datetime
    barrier: int | None = None
    form: str | None = None
    """The card's form string, most recent run last."""
    starts: list[RecentStart] = []


class RaceRunners(Model):
    """One race with its shortest-priced runners.

    `runners` is empty when no runner has a fixed win price, and `unavailable`
    says why.
    """

    event_id: str
    name: str
    sport: Sport
    scheduled_start_at: datetime
    country: str | None = None
    distance_meters: int | None = None
    runners: list[RankedRunner] = []
    unpriced_runners: int = 0
    """Runners still in the race without a price. One could be shorter than those listed."""
    unavailable: UnavailablePrices | None = None


class RunnersPage(Page[RaceRunners]):
    items: list[RaceRunners] = []
