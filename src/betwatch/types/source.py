from __future__ import annotations

from .common import Model, Pool
from .coverage import Coverage
from .enums import SourceKind, SourceStatus
from .page import Page


class Source(Model):
    id: str
    name: str
    kind: SourceKind
    brand: str | None = None
    # Licensing country of a bookmaker, lower-case ISO 3166-1 alpha-2 ("au",
    # "nz", "gb", "us", ...). Totes carry theirs in pool; the exchange has none.
    region: str | None = None
    jurisdictions: list[str] = []
    currency: str | None = None
    # Betfair only: units of each ISO 4217 currency per 1 unit of `currency` (GBP).
    # Empty while Betwatch has no rates.
    exchange_rates: dict[str, float] = {}
    pricing_group: str | None = None
    capabilities: list[str] = []
    pool: Pool | None = None
    status: SourceStatus = "unknown"
    event_id: str | None = None
    coverage: list[Coverage] = []


class SourcePage(Page[Source]):
    items: list[Source] = []
