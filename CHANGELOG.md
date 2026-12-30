## [2026.12.30b1](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2026.12.30b1) - 2026-12-30

### Features

- **runners**: Find favourites and recent form in one request ([88963d6](https://github.com/betwatch/betwatch-sdk-python/commit/88963d699f3be5f7ba5c7f64bbb5009a7dfe03c5))
- Skip tiny Betfair offers with rollup and convert exchange amounts ([d09379e](https://github.com/betwatch/betwatch-sdk-python/commit/d09379eeff91f7bf180aac114cd01918d0798904))

### Build and CI

- Import the wheel after pip install --pre ([8c048b4](https://github.com/betwatch/betwatch-sdk-python/commit/8c048b465cddbd5ddb4e0c5ef14ea660a2ad8172))

## [2026.12.25b1](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2026.12.25b1) - 2026-12-25

Targets Public API `2026.12.24.3` (CalVer contract, wire-compatible with `2.13.0`).

### Features

- Add sync + async `client.snapshot_all(scope)` (auto-paginated merged `ScopeSnapshot`) and `client.watch_scope(scope)` (`ScopeWatch` / `AsyncScopeWatch` with automatic pagination, `follow()`, and `ResyncRequired`/`resync_token` recovery).
- Add O(1) index-backed trading & lookup helpers on `EventSnapshot` and `ScopeSnapshot`: `active_entrants()`, `entrant_for()`, `market_for()`, `coverage_for()`, `exchange_market()`, `best_lay()`, `prices_by_source()`, `market_overround()`, plus `ScopeSnapshot.event_for()`, `best_price()`, `lowest_price()`, `price()`, denormalized `ScopeSnapshot.to_records()`, `Odds.spread`, and `client.api_version` (`X-API-Version`).

### Performance

- Eliminate O(N_all_odds) scans in `ScopeSnapshot`: skip `_fold_odds_for_event` on status-unchanged `EventFrame`s, index odds by `(event_id, market)` and `event_id` for O(event_quotes) `quotes()` and event folding (~50–300× faster on full racedays), and defer index metadata stamping to once per `ScopeSnapshot.merge()`.

### Bug fixes

- **streaming**: Honor bounded `client.max_retries` on retryable initial-connect statuses (`503`, `429`) and cap initial-connect `TransportError` retries when `reconnect=True`; align pre-sync clean EOF (when no provisional frames were yielded) with `MAX_BOOTSTRAP_RESTARTS`.
- **examples**: Update `examples/first_full_book.py` to use `snapshot_all()`, pass `frames=("odds", "coverage")`, and fix the `book.full` docstring.

## [2026.12.24b1](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2026.12.24b1) - 2026-12-24

### Features

- Version releases by date ([b9c35cf](https://github.com/betwatch/betwatch-sdk-python/commit/b9c35cf008a6ebd3c861bb6988a006d743cc42f0))
- Use CalVer without a suffix on the day's first release ([79ef141](https://github.com/betwatch/betwatch-sdk-python/commit/79ef141317d5697df9cf7e3e0ad1776e04346c04))

## [2.0.0b10](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b10) - 2026-12-24

Targets Public API `2.13.0` (**breaking release**). See the [API 2.13.0 Migration Guide](https://beta.betwatch.com/docs/api/migration-2-13) for complete before/after REST, SSE, MCP, and Python SDK upgrade instructions.

### Breaking

- **Natural composite quote keys (no synthetic `odd_` IDs):** `Odds` drops `id`, `source`, `entrant_name`, `entrant_number`, `observed_at`, `last_recorded`, and duplicate top-level `best_back`/`best_lay`/`last`. Quotes are keyed naturally by `(event_id, market, entrant_id | outcome_key, source_id)` (`quote.natural_key`), and `client.odds.retrieve()` is removed in favor of `client.odds.list(event=..., market=..., entrant=..., source=...)`.
- **Unified `Odds` status, price, opening & exchange shapes:** Replace embedded `source` with `source_id` + `kind` (`fixed|tote|exchange`), rename `first_recorded` -> `first_seen`, collapse `state` + `confirmation` into one `status` (`open|suspended|withdrawn|settled`, with `price` / `exchange.back`/`lay` populated iff `status == "open"` and retained non-tradable prices in `last_price`), simplify `OddsHistoryItem` to `{price, at}`, and switch `ExchangeRunner` to `(price, size)` tuple ladders, grouped `sp` (`ExchangeSP`), and major-unit float `matched` (with ergonomic `.best_back`, `.best_back_size`, `.best_lay`, `.best_lay_size`, and `.last_traded` properties).
- **Domain-native event, entrant & coverage models:** Unify `Money` to major-unit `{amount, currency}`; drop `start_at` in favor of `scheduled_start_at` and `actual_start_at`; move dividends from `Event.racing` to top-level `Event.dividends` (`include="dividends"`); move runner form/breeding and notes to SSE-safe `Entrant.profile` (`include="profile"`) and `Entrant.notes` (`include="notes"`); replace `Entrant.entry_state` with `omitted`; collapse `Coverage` into one `status` (`open|suspended|closed`) + `book.full: bool` + hoisted `ExchangeMarket` + `updated_at`.
- **Renamed filter parameters & stream defaults:** Rename `key` -> `market` and `source_kind` -> `kind` (`fixed|tote|exchange`) on odds & summary endpoints; rename `include` flags (`dividends`, `profile`, `notes`, `firstFull`, `settled`, `coverage`, `history`); default SDK streams to `depth="top"`.
- **Typed `StreamResync.reason`:** Narrowed to `ResyncReason` (`entity_merged|stream_reset|scope_changed|cursor_expired|unknown`).

### Features

- Add bookmaker-declared `Odds.opening` (`OpeningPrice: {price, at?}`) alongside `first_seen`.
- Split `client.events.summary()` (`GET /v2/events/{id}/summary`, returning `EventSummary` with `best_source_ids`) from `client.events.snapshot()` (which always returns a non-nullable `stream` continuation).
- Add sports & international models and filters: `Market` + `MarketFrame`, `EventFixture` (`format`), `CompetitionRef`, `CompetitorRef` (`participants[]`), `EventLink.external_ids`, UK/international `EachWayTerms`/`MarketTerms`, expanded `Source` (`brand`, `jurisdictions`, `currency`, `pricing_group`, `capabilities`, `status`, open `region`), `sources.list(region=..., kind=..., pricing_group=...)`, `main_only`, `outcome`, `market_kind`, `competition`, `depth="top"|"full"`, and `X-RateLimit-Cost` (`RateLimit.cost`).
- Harden `EventSnapshot.apply()` and add `ScopeSnapshot.apply()` with monotonic `rev` fencing, `EntrantFrame` `profile`/`notes` preservation, once-only `coverage.book.first_full` preservation, `MarketFrame` upserts, and domain-aware `event.status` folding (`racing` vs `fixture`).
- Support relaxed cursor pagination (`after`/`before` alone on `odds.list()` and `entrants.list()`).
- Add zero-wire-cost decimal odds math helpers: `to_american()`, `to_fractional()`, `implied_prob()`, `overround()`, and `devig()`.

## [2.0.0b9](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b9) - 2026-12-15

### Features

- Default to zstd compression across REST and SSE (API 2.9.0) ([828d105](https://github.com/betwatch/betwatch-sdk-python/commit/828d105467ac9c1973374cf7dba867f5c5ea5bcd))

### Performance

- Harden beta SDK performance, streaming reliability, and API 2.8.0 alignment ([35928d7](https://github.com/betwatch/betwatch-sdk-python/commit/35928d7ecb5007395eb59a47203b890596525aff))

## [2.0.0b8](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b8) - 2026-12-15

### Features

- Expose Betfair BSP, matched volume, exchange histories and bookmaker race links ([a6c632c](https://github.com/betwatch/betwatch-sdk-python/commit/a6c632c90d05ca4d2597b1235c50410d73879bb4))

## [2.0.0b7](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b7) - 2026-10-31

### Features

- Support racing form and confirmed compact price comparisons ([c911493](https://github.com/betwatch/betwatch-sdk-python/commit/c911493bb770ad4f9a01ec8aabd1d0f3b1ec32e0))
- Follow public API contract 2.5.0 ([76e7403](https://github.com/betwatch/betwatch-sdk-python/commit/76e74039552786eee4367ff797c5acd34e65aa3e))

## [2.0.0b6](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b6) - 2026-10-30

### Features

- [**breaking**] Follow public API contract 2.3.0 ([cd2e072](https://github.com/betwatch/betwatch-sdk-python/commit/cd2e072b6a27f3d629e67507dfe95f4efe416e57))

## [2.0.0b5](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b5) - 2026-10-30

### Features

- Follow public API contract 2.2.0 ([d01aa65](https://github.com/betwatch/betwatch-sdk-python/commit/d01aa65f85bf16719f2d7d891fa6708058777a5e))

### Documentation

- **readme**: Benchmark 2.x against the 1.x GraphQL client ([6394d5e](https://github.com/betwatch/betwatch-sdk-python/commit/6394d5e0921bd0fd94400db145f8118230178a3c))
- Capture the first full card per race with coverage books ([e473a0f](https://github.com/betwatch/betwatch-sdk-python/commit/e473a0fc91e3d86fdec6ab7ec4c2715843590b31))

## [2.0.0b4](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b4) - 2026-10-27

### Bug fixes

- **errors**: Treat a 409 without a Betwatch code as a plain API error ([ea9ef3a](https://github.com/betwatch/betwatch-sdk-python/commit/ea9ef3a2c7a60e5389f81e59336615977954587a))

### Documentation

- Rewrite the README for customers ([8b1e802](https://github.com/betwatch/betwatch-sdk-python/commit/8b1e802fc23462e9247e1ee1a481c9bc86bb9cf8))

### Build and CI

- **sdist**: Ship CONTRIBUTING.md and CHANGELOG.md ([69a630e](https://github.com/betwatch/betwatch-sdk-python/commit/69a630e18780fae607822b7449d059210d99aeb4))

## [2.0.0b3](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b3) - 2026-10-27

### Features

- Add scoped snapshot and streaming ergonomics ([6fb88e8](https://github.com/betwatch/betwatch-sdk-python/commit/6fb88e87903be708b74797bd6cb882cc2f894840))
- Follow public API contract 2.1.0 ([2820d7e](https://github.com/betwatch/betwatch-sdk-python/commit/2820d7e681f1722703ee14412aa3a065bedf74b1))
- **snapshot**: Keep a card current with EventSnapshot.apply(frame) ([f933510](https://github.com/betwatch/betwatch-sdk-python/commit/f933510041fc2969b0041a2f1bfbac0bf9bf08d0))

### Bug fixes

- **client**: Encode REST filters as CSV ([c0b6e27](https://github.com/betwatch/betwatch-sdk-python/commit/c0b6e27dce6932723d06e051e2e4da7e77c85c5d))
- **ci**: Verify installed SDK version from metadata ([82c7fe0](https://github.com/betwatch/betwatch-sdk-python/commit/82c7fe0ba5706ea8788ed7e31d15f1cf9616e3b1))

### Performance

- **decode**: Decode REST and SSE straight into typed structs ([d00256e](https://github.com/betwatch/betwatch-sdk-python/commit/d00256e82fd36965d45e684a6156b8f20729b5c4))

### Build and CI

- **release**: Generate the changelog and GitHub release from commits ([b562119](https://github.com/betwatch/betwatch-sdk-python/commit/b56211964fecee7953dc8b0b8a891743741537ec))

## [2.0.0b2](https://github.com/betwatch/betwatch-sdk-python/releases/tag/v2.0.0b2) - 2026-08-27

### Features

- Decode snapshot odds_set and drop the AU-only firehose window ([6e3a344](https://github.com/betwatch/betwatch-sdk-python/commit/6e3a34471a2ae060c62352aff4d3a4e355e6bd5a))
- Rewrite the client for the public /v1 REST and SSE API ([8627432](https://github.com/betwatch/betwatch-sdk-python/commit/8627432276ceea4ba52feff88d4273477092da0a))
- Align the client with the final public /v1 contract ([52ce06c](https://github.com/betwatch/betwatch-sdk-python/commit/52ce06ca6fd95af3407df8eda8ef6314123470b1))
- Pin stream recovery and requestId to the final contract ([7c03856](https://github.com/betwatch/betwatch-sdk-python/commit/7c038565ef357fe7274bfe1e41ccead709d01330))
- Move bootstrap progress and change tracking into the SDK ([aafd1fc](https://github.com/betwatch/betwatch-sdk-python/commit/aafd1fc95a07b706e0ada507cc87837f96996131))
- Add a stream-timing tool and track the papercuts log ([52bddc7](https://github.com/betwatch/betwatch-sdk-python/commit/52bddc7e2a8d396229b0b062719a1e34ee9ceade))
- Bootstrap a whole scope over REST instead of waiting for a snapshot ([874b4c2](https://github.com/betwatch/betwatch-sdk-python/commit/874b4c2cbbcd0d676fa32d70655feb3febb6d371))
- Bootstrap any scope with one call, and delete ScopeWatch ([a4125ec](https://github.com/betwatch/betwatch-sdk-python/commit/a4125ec706c7ddc543d952055679c23c436480ef))
- Add a gate runner and a drop-rate mode to the stream timer ([f552b18](https://github.com/betwatch/betwatch-sdk-python/commit/f552b18990fb7b80f7cfcf1a665410507b25da22))
- Target public /v2 and drop market/outcome collections ([1dfea02](https://github.com/betwatch/betwatch-sdk-python/commit/1dfea02af3322f5b4ca2260e5670626b1bc89592))

### Bug fixes

- **examples**: Print live ticks, not the snapshot dump ([dc04cae](https://github.com/betwatch/betwatch-sdk-python/commit/dc04cae2cc0e5d2460d29f8be222cde1c454fe06))
- Stop silently restarting a bootstrap that lost its connection ([ea18b86](https://github.com/betwatch/betwatch-sdk-python/commit/ea18b86c1a3f41412c891204c70c87df473e2723))
- Replay the market, outcome and entrant filters a continuation carries ([87f6a26](https://github.com/betwatch/betwatch-sdk-python/commit/87f6a26179d30f50bc2dccd44a3eaf54a64a4742))
- Measure the path that exists, and use the cursor to attach sooner ([8882c86](https://github.com/betwatch/betwatch-sdk-python/commit/8882c86dff2e47b8d2f33e6ce8b09b3ea33069fc))
- Name an undeclared redirect instead of failing inside the decoder ([751a68c](https://github.com/betwatch/betwatch-sdk-python/commit/751a68c92cb32290a5ee8e0d96d5cd7a1c1633be))
- Follow GET /v2/events/snapshot ([f255019](https://github.com/betwatch/betwatch-sdk-python/commit/f2550197c9588d7bce089ab5f08cde701a8c403b))

### Refactors

- Delete both server compensations ([b432ed4](https://github.com/betwatch/betwatch-sdk-python/commit/b432ed4d888bb71a163b5b39a8451242c854e589))

### Documentation

- State plainly that watch_scope does not bootstrap prices ([b7ae851](https://github.com/betwatch/betwatch-sdk-python/commit/b7ae851f2966a4dd1d3bcdb5f310c2f1a25793fb))
- Mark the two server compensations as temporary ([cb225fb](https://github.com/betwatch/betwatch-sdk-python/commit/cb225fb3a0eff4cf089a22fc44adc6fcab1447e5))
- A 3xx is never Betwatch, and derived ids do not survive a merge ([707b82f](https://github.com/betwatch/betwatch-sdk-python/commit/707b82f587fcf736f19909ca795fd1500a8cf911))

### Build and CI

- Run ruff from the project lockfile in pre-commit ([fdaa3c3](https://github.com/betwatch/betwatch-sdk-python/commit/fdaa3c32d50552d7c15e7540611201ee090e4642))
- Install the wheel into the interpreter the smoke test runs ([fffe386](https://github.com/betwatch/betwatch-sdk-python/commit/fffe38624064fcb0aa611dc90ff2e9c722a171e1))


## v1.7.3 (2026-03-28)

### Fix

- add missing bookmakers

## v1.7.2 (2025-11-25)

## v1.7.1 (2025-11-25)

### Fix

- **deps**: update requirements lock files for CI/CD compatibility

## v1.7.0 (2025-11-25)

### Fix

- **enums**: handle unknown enum values gracefully to prevent crashes

## v1.4.4 (2024-12-05)

## v1.4.3 (2024-12-03)

### Fix

- remove race_id for now pending api updates
- ensure race_id and selection_id is passed through to price updates
- add PremiumBet
