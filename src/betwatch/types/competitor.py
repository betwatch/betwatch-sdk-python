from __future__ import annotations

from datetime import datetime

import msgspec

from .common import Model, Parent
from .enums import CompetitorKind, Sport
from .page import Page
from .venue import Venue


class CompetitorRef(Model):
    """Lightweight team or player reference on sports snapshots and summaries."""

    id: str
    kind: CompetitorKind
    name: str
    short_name: str | None = None
    team_id: str | None = None
    number: str | None = None
    position: str | None = None


class Competitor(Model):
    id: str
    sport: Sport
    kind: CompetitorKind
    name: str
    sex: str | None = None
    colour: str | None = None
    foal_date: datetime | None = None
    foal_date_precision: str | None = None
    sire: Parent | None = None
    dam: Parent | None = None
    updated_at: datetime | None = None


class CompetitorRun(Model):
    """A known past start, not a complete career record. None means unknown."""

    event_id: str
    entrant_id: str
    scheduled_start_at: datetime
    race_number: int
    number: int
    actual_start_at: datetime | None = None
    venue: Venue | None = None
    distance_meters: int | None = None
    class_: str | None = msgspec.field(default=None, name="class")
    barrier: int | None = None
    finish: int | None = None
    field_size: int | None = None
    starting_price: float | None = None
    winning_margin: float | None = None
    run_time: float | None = None
    winner_time: float | None = None
    first_split: float | None = None
    settling_position: int | None = None
    weight_kg: float | None = None
    winner: str | None = None
    track_condition: str | None = None


class ReportedRun(Model):
    """A run only bookmakers' form guides report, so it has no event ID."""

    date: str
    """Venue-local, YYYY-MM-DD."""
    trial: bool = False
    """A trial is not a start."""
    venue: str | None = None
    distance_meters: int | None = None
    class_: str | None = msgspec.field(default=None, name="class")
    finish: int | None = None
    field_size: int | None = None
    starting_price: float | None = None
    winning_margin: float | None = None
    run_time: float | None = None
    winner_time: float | None = None
    first_split: float | None = None
    settling_position: int | None = None
    weight_kg: float | None = None
    winner: str | None = None
    track_condition: str | None = None


class CompetitorForm(Page[CompetitorRun]):
    """One page of past starts.

    `history_limited` means the plan hides older starts, from before
    `history_from`. The 10 most recent starts are always returned.
    `reported_runs` comes with the first page only.
    """

    items: list[CompetitorRun] = []
    reported_runs: list[ReportedRun] = []
    history_limited: bool = False
    history_from: datetime | None = None
