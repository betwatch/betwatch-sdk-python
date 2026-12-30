from __future__ import annotations

from datetime import datetime

from .common import Model
from .competitor import CompetitorRef
from .coverage import Coverage
from .entrant import Entrant
from .enums import MarketKey, PriceKind, UnavailableReason
from .event import Event
from .market import Market


class PriceSummary(Model):
    """Per-market, per-product-kind aggregated price comparison."""

    market: MarketKey
    kind: PriceKind
    best: float
    best_source_ids: list[str]
    median: float
    source_count: int
    latest_checked_at: datetime
    oldest_checked_at: datetime
    places_paid: int | None = None


class SelectionSummary(Model):
    """Per-runner (racing) or per-outcome (sports) price summary row."""

    name: str
    entrant_id: str | None = None
    market: MarketKey | None = None
    outcome_key: str | None = None
    number: int | None = None
    line: float | None = None
    competitor_id: str | None = None
    prices: list[PriceSummary] = []


class UnavailablePrices(Model):
    """Why a price kind has no open price."""

    kind: PriceKind
    reason: UnavailableReason
    newest_checked_at: datetime | None = None


class EventSummary(Model):
    """Compact point-in-time price comparison (`GET /v2/events/{id}/summary`)."""

    event: Event
    entrants: list[Entrant] = []
    participants: list[CompetitorRef] = []
    markets: list[Market] = []
    summary: list[SelectionSummary] = []
    unavailable: list[UnavailablePrices] = []
    max_age: int = 120
    coverage: list[Coverage] = []
