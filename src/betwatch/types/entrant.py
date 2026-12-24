from __future__ import annotations

from datetime import datetime

import msgspec

from .common import Model, NamedPerson, Parent
from .enums import DeductionKind, EntryState
from .page import Page


class Deduction(Model):
    """Late-scratching or UK Rule 4 deduction, in minor units per unit (0-100).

    `official` is the home tote's figure and `unanimous` means every book
    agrees; both carry `win_cents`/`place_cents` (cents in $1 or pence in £1).
    `range` means the books disagree and carries `win_min`/`win_max`/
    `place_min`/`place_max` instead. A component the source did not state is
    None, not zero.
    """

    kind: DeductionKind
    win_cents: int | None = None
    place_cents: int | None = None
    win_min: int | None = None
    win_max: int | None = None
    place_min: int | None = None
    place_max: int | None = None


class EntrantNoteRun(Model):
    """Previous run referenced by a pre-race editorial note."""

    starts_ago: int | None = None
    venue_name: str | None = None
    event_id: str | None = None
    start_time: datetime | None = None
    race_number: int | None = None
    distance: int | None = None


class EntrantNote(Model):
    """Structured race-call / editorial note attached under `include="enrichment"`."""

    text: str
    signal: str
    category: str
    phase: str
    impact: str | None = None
    basis: str | None = None
    marker_metres: int | None = None
    run: EntrantNoteRun | None = None


class EntrantRacing(Model):
    """Core live runner metadata (present on REST and SSE entrant frames)."""

    number: int = 0
    barrier: int | None = None
    barrier_row: int | None = None
    weight_kg: float | None = None
    rider_claim_kg: float | None = None
    gear: str | None = None
    blinkers: bool | None = None
    emergency: bool | None = None
    scratched_at: datetime | None = None
    deduction: Deduction | None = None
    rider: NamedPerson | None = None
    trainer: NamedPerson | None = None


class EntrantEnrichment(Model):
    """Static runner enrichment attached only with `include="enrichment"` on REST."""

    form: str | None = None
    sex: str | None = None
    colour: str | None = None
    sire: Parent | None = None
    dam: Parent | None = None
    pre_race_notes: list[EntrantNote] = []
    post_race_notes: list[EntrantNote] = []


class Entrant(Model):
    id: str
    event_id: str
    competitor_id: str
    name: str
    entry_state: EntryState
    scratched: bool = False
    vacant: bool = False
    racing: EntrantRacing = msgspec.field(default_factory=EntrantRacing)
    enrichment: EntrantEnrichment | None = None
    updated_at: datetime | None = None

    @property
    def number(self) -> int:
        return self.racing.number


class EntrantPage(Page[Entrant]):
    items: list[Entrant] = []
