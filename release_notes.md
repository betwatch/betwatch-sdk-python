## [2.0.0b10] - 2026-12-24

### Breaking Changes & Highlights (Public API `2.11.0`)

- **Natural composite quote keys (no synthetic `odd_` IDs):** `Odds` drops `id`, `source`, `entrant_name`, `entrant_number`, and duplicate top-level `best_back`/`best_lay`/`last`. Every quote is keyed by `quote.natural_key` (`(event_id, market, entrant_id | outcome_key, source_id)`), and `client.odds.retrieve()` is replaced by scoped `client.odds.list(...)`.
- **Intuitive fixed, tote, and exchange quotes:** `Odds` adds `kind` (`"fixed" | "tote" | "exchange"`), separates tradable `price` from retained `last_price`, and uses `(price, size)` tuple ladders, major-unit float `matched`, and grouped `sp` (`ExchangeSP`) on `ExchangeRunner` with ergonomic `.best_back`, `.best_back_size`, `.best_lay`, `.best_lay_size`, and `.last_traded` properties.
- **Hoisted Betfair market metadata & UK/international terms:** `Coverage` adds `exchange` (`ExchangeMarket` with the 15 hoisted market fields + `currency`), `each_way`, `terms` (`bog`, `nrnb`, `extra_places`, `sp_available`), and `rev`. `Source` adds `brand`, `jurisdictions`, `currency`, `pricing_group`, `capabilities`, and open ISO alpha-2 `region`.
- **Sports-ready canonical markets & fixtures:** Added `Market` (`markets[]`), `MarketFrame`, `EventFixture`, `CompetitionRef`, `CompetitorRef` (`participants[]`), and `outcome`/`market_kind`/`competition` filters.
- **Split `/summary` from `/snapshot`:** Added `client.events.summary()` (`EventSummary`, `best_source_ids`). `client.events.snapshot()` always returns a non-nullable `stream` continuation.
- **Separated enrichment & timestamps:** Dropped `start_at` in favor of `scheduled_start_at` and `actual_start_at`; moved static enrichment into `Event.enrichment` and `Entrant.enrichment` (`include="enrichment"`).
- **Stream defaults & local state hardening:** SDK streams default to `depth="top"`. `EventSnapshot.apply()` and `ScopeSnapshot.apply()` enforce monotonic `rev` fencing, preserve `entrant.enrichment` and once-only `coverage.book.first_full`, handle `MarketFrame`, and apply domain-aware `event.status` folding (`racing` vs `fixture`).
