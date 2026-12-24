from __future__ import annotations

from datetime import datetime

from .common import Model, PriceLevel
from .enums import ExchangeOutcomeState, MarketKey, OddsStatus, PriceKind
from .page import Page


class OddsHistoryItem(Model):
    price: float
    at: datetime


class OpeningPrice(Model):
    """Bookmaker-declared opening price (`at` present only when provider-supplied)."""

    price: float
    at: datetime | None = None


class ExchangeSP(Model):
    """Betfair Starting Price projections, reconciled BSP, and SP ladders."""

    actual: float | None = None
    near: float | None = None
    far: float | None = None
    back: list[PriceLevel] = []
    lay: list[PriceLevel] = []


class ExchangeRunner(Model):
    """Runner/selection-level exchange state.

    Market-level Betfair metadata (including `currency` and market total
    `matched`) lives once per market on `Coverage.exchange` (`ExchangeMarket`).
    Ladder entries are `(price, size)` tuples with size in major units of
    `Coverage.exchange.currency`.
    """

    status: ExchangeOutcomeState
    selection_id: int | None = None
    back: list[PriceLevel] = []
    lay: list[PriceLevel] = []
    last: float | None = None
    matched: float | None = None
    traded: list[PriceLevel] = []
    sp: ExchangeSP | None = None
    adjustment_factor: float | None = None
    handicap: float | None = None
    removal_date: str | None = None
    back_history: list[OddsHistoryItem] = []
    lay_history: list[OddsHistoryItem] = []
    last_history: list[OddsHistoryItem] = []


class Odds(Model):
    """One source's quote on one selection in one market.

    Quotes carry no synthetic ID. Every quote is uniquely identified by its
    natural 4-tuple `(event_id, market, entrant_id or outcome_key, source_id)`
    available via `.natural_key`.

    Tradability invariant:
    - Fixed and tote quotes (`kind in ("fixed", "tote")`) populate `price` ONLY
      when `status == "open"`; non-tradable retained prices live in `last_price`.
    - Exchange quotes (`kind == "exchange"`) populate `exchange.back` and
      `exchange.lay` ONLY when `status == "open"`. Read `.best_back`,
      `.best_back_size`, `.best_lay`, `.best_lay_size`, and `.last_traded` for
      top-of-book access.
    """

    event_id: str
    market: MarketKey
    source_id: str
    kind: PriceKind
    status: OddsStatus
    entrant_id: str | None = None
    outcome_key: str | None = None
    places_paid: int | None = None
    price: float | None = None
    last_price: float | None = None
    exchange: ExchangeRunner | None = None
    history: list[OddsHistoryItem] | None = None
    first_seen: OddsHistoryItem | None = None
    opening: OpeningPrice | None = None
    rev: str | None = None
    checked_at: datetime | None = None
    updated_at: datetime | None = None

    @property
    def selection(self) -> str:
        """Selection key: `entrant_id` on racing or `outcome_key` on sports."""
        return self.entrant_id or self.outcome_key or ""

    @property
    def natural_key(self) -> tuple[str, str, str, str]:
        """Natural composite quote identity `(event_id, market, selection, source_id)`."""
        return (self.event_id, self.market, self.selection, self.source_id)

    @property
    def best_back(self) -> float | None:
        return self.exchange.back[0][0] if self.exchange and self.exchange.back else None

    @property
    def best_back_size(self) -> float | None:
        return self.exchange.back[0][1] if self.exchange and self.exchange.back else None

    @property
    def best_lay(self) -> float | None:
        return self.exchange.lay[0][0] if self.exchange and self.exchange.lay else None

    @property
    def best_lay_size(self) -> float | None:
        return self.exchange.lay[0][1] if self.exchange and self.exchange.lay else None

    @property
    def spread(self) -> float | None:
        """Best lay minus best back for exchange quotes when both sides exist."""
        back = self.best_back
        lay = self.best_lay
        if back is None or lay is None:
            return None
        return lay - back

    @property
    def last_traded(self) -> float | None:
        return self.exchange.last if self.exchange else None


class OddsPage(Page[Odds]):
    items: list[Odds] = []
