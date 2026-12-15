from __future__ import annotations

from datetime import datetime

from .common import Model, Money, PriceLevel
from .enums import ExchangeMarketState, ExchangeOutcomeState, MarketKey, OddsState
from .page import Page
from .source import Source


class Exchange(Model):
    market_state: ExchangeMarketState
    outcome_state: ExchangeOutcomeState
    in_play: bool = False
    back: list[PriceLevel] = []
    lay: list[PriceLevel] = []
    last: float | None = None
    market_id: str | None = None
    selection_id: int | None = None
    starting_price: float | None = None
    near_starting_price: float | None = None
    far_starting_price: float | None = None
    matched: Money | None = None
    market_matched: Money | None = None
    traded_volume: list[PriceLevel] = []
    sp_back_stake_taken: list[PriceLevel] = []
    sp_lay_liability_taken: list[PriceLevel] = []
    adjustment_factor: float | None = None
    handicap: float | None = None
    removal_date: str | None = None
    bsp_reconciled: bool | None = None
    market_base_rate: float | None = None
    discount_allowed: bool | None = None
    cross_matching: bool | None = None
    bet_delay: int | None = None
    market_version: int | None = None
    market_complete: bool | None = None
    runners_voidable: bool | None = None
    number_of_winners: int | None = None
    number_of_runners: int | None = None
    number_of_active_runners: int | None = None
    back_history: list[OddsHistoryItem] = []
    lay_history: list[OddsHistoryItem] = []
    last_history: list[OddsHistoryItem] = []


class OddsHistoryItem(Model):
    price: float
    updated_at: datetime
    observed_at: datetime | None = None


class Odds(Model):
    """One source's win or place price on one entrant.

    For the first full card Betwatch saw, read `Coverage.book.first_full`.
    """

    id: str
    event_id: str
    key: MarketKey
    source: Source
    state: OddsState
    places_paid: int | None = None
    price: float | None = None
    exchange: Exchange | None = None
    entrant_id: str | None = None
    entrant_name: str | None = None
    entrant_number: int | None = None
    confirmation: str | None = None
    checked_at: datetime | None = None
    best_back: float | None = None
    best_lay: float | None = None
    last: float | None = None
    history: list[OddsHistoryItem] | None = None
    first_recorded: OddsHistoryItem | None = None
    last_recorded: OddsHistoryItem | None = None
    observed_at: datetime | None = None
    updated_at: datetime | None = None


class OddsPage(Page[Odds]):
    items: list[Odds] = []
