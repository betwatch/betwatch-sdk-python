## [2.0.0b10] - 2026-12-24

Targets Public API `2.13.0` (**breaking release**). See the [API 2.13.0 Migration Guide](https://beta.betwatch.com/docs/api/migration-2-13) for complete before/after REST, SSE, MCP, and Python SDK upgrade instructions.

### Breaking

- **Natural composite quote keys (no synthetic `odd_` IDs):** `Odds` drops `id`, `source`, `entrant_name`, `entrant_number`, `observed_at`, `last_recorded`, and duplicate top-level `best_back`/`best_lay`/`last`. Every quote is keyed by `quote.natural_key` (`(event_id, market, entrant_id | outcome_key, source_id)`), and `client.odds.retrieve()` is removed in favor of scoped `client.odds.list(...)`.
- **Intuitive fixed, tote, and exchange quotes (one `status`, one rule):** `Odds` adds `kind` (`"fixed" | "tote" | "exchange"`), collapses `state` + `confirmation` into one `status` (`"open" | "suspended" | "withdrawn" | "settled"`), populates `price` / `exchange.back`/`lay` iff `status == "open"` (retained non-tradable prices in `last_price`), renames `first_recorded` -> `first_seen`, simplifies `OddsHistoryItem` to `{price, at}`, and uses `(price, size)` tuple ladders, major-unit float `matched`, and grouped `sp` (`ExchangeSP`) on `ExchangeRunner` with ergonomic `.best_back`, `.best_back_size`, `.best_lay`, `.best_lay_size`, and `.last_traded` properties.
- **Clean domain-native models & unified money:** `Money` uses major-unit `{amount, currency}` everywhere; `start_at` is dropped in favor of `scheduled_start_at` and `actual_start_at`; dividends move to `Event.dividends` (`include="dividends"`); runner form/breeding and notes move to SSE-safe `Entrant.profile` (`include="profile"`) and `Entrant.notes` (`include="notes"`); `Entrant.entry_state` is replaced by `omitted`; and `Coverage` collapses to one `status` (`open|suspended|closed`) + `book.full: bool` + hoisted `exchange` (`ExchangeMarket`), `each_way`, `terms`, `rev`, and `updated_at`.
- **Renamed filters, typed resync & stream defaults:** Rename `key` -> `market` and `source_kind` -> `kind` (`fixed|tote|exchange`) on odds & summary; SDK streams default to `depth="top"`; `StreamResync.reason` is typed (`ResyncReason`).

### Highlights

- **Bookmaker opening prices:** Added `Odds.opening` (`OpeningPrice: {price, at?}`) alongside `first_seen`.
- **Split `/summary` from `/snapshot`:** Added `client.events.summary()` (`EventSummary`, `best_source_ids`). `client.events.snapshot()` always returns a non-nullable `stream` continuation.
- **Sports-ready markets, filters & `X-RateLimit-Cost`:** Added `Market` (`markets[]`), `MarketFrame`, `EventFixture` (`format`), `CompetitionRef`, `CompetitorRef` (`participants[]`), `main_only`, `outcome`/`market_kind`/`competition` filters, `?kind=fixed|tote|exchange` on odds & summary, `?region=`/`?kind=`/`?pricing_group=` on `sources.list()`, `Source.status`, and `RateLimit.cost`.
- **State hardening & local math helpers:** `EventSnapshot.apply()` and `ScopeSnapshot.apply()` enforce monotonic `rev` fencing, preserve `entrant.profile`, `entrant.notes`, and once-only `coverage.book.first_full`, handle `MarketFrame`, and apply domain-aware `event.status` folding (`racing` vs `fixture`). Added zero-wire helpers `to_american()`, `to_fractional()`, `implied_prob()`, `overround()`, and `devig()`.
