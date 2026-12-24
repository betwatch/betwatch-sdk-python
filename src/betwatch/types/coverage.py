from __future__ import annotations

from datetime import datetime

from .common import Model
from .enums import CoverageStatus, ExchangeMarketState, MarketKey


class EachWayTerms(Model):
    """Each-way settlement terms offered by a bookmaker on a market."""

    places: int
    fraction_num: int
    fraction_den: int


class MarketTerms(Model):
    """Per-source market concessions and settlement terms."""

    bog: bool = False
    nrnb: bool = False
    extra_places: bool = False
    sp_available: bool = False


class ExchangeMarket(Model):
    """Market-level Betfair metadata, carried once per `(event_id, market, source_id)`."""

    status: ExchangeMarketState
    in_play: bool = False
    base_rate: float = 0.0
    discount_allowed: bool = False
    cross_matching: bool = False
    bet_delay: int = 0
    version: int = 0
    complete: bool = False
    runners_voidable: bool = False
    number_of_winners: int = 0
    number_of_runners: int = 0
    number_of_active_runners: int = 0
    market_id: str | None = None
    currency: str | None = None
    matched: float | None = None
    bsp_market: bool = False
    bsp_reconciled: bool = False


class CoverageBookPrice(Model):
    """One active entrant's price at the moment the book first became full."""

    entrant_id: str
    price: float
    observed_at: datetime


class CoverageBook(Model):
    """How much of a market one source has priced, counted over active entrants.

    - `active`: entrants not scratched, not a vacant box, and not a reserve that
      has not taken a box.
    - `priced`: active entrants with a current price from this source.
    - `full`: True when every active entrant has a current price.
    - `full_at`: when the book first became full. Set once; a later scratching
      or suspension does not move it.
    - `first_full`: every active entrant's price at `full_at` — opt-in on REST
      (`include="firstFull"`), emitted once on SSE when `full_at` first appears.
    """

    active: int
    priced: int
    full: bool = False
    full_at: datetime | None = None
    first_full: list[CoverageBookPrice] | None = None


class Coverage(Model):
    """One source's coverage of one market.

    Keyed naturally by `(event_id, market, source_id)`. `status` is `"open"`,
    `"suspended"`, or `"closed"`. `book` reports how many active runners are
    priced (`book.full` for whether the card is full); `exchange` carries
    Betfair market-level metadata; `each_way` and `terms` carry UK/international
    bookmaker concessions.
    """

    event_id: str
    market: MarketKey
    source_id: str
    status: CoverageStatus
    places_paid: int | None = None
    each_way: EachWayTerms | None = None
    terms: MarketTerms | None = None
    book: CoverageBook | None = None
    exchange: ExchangeMarket | None = None
    rev: str | None = None
    updated_at: datetime | None = None

    @property
    def natural_key(self) -> tuple[str, str, str]:
        return (self.event_id, self.market, self.source_id)
