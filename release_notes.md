## [2026.12.25b1] - 2026-12-25

Targets Public API `2026.12.24.3` (CalVer contract, wire-compatible with `2.13.0`).

### Highlights

- **Multi-race bootstrap & auto-resync:** Added sync + async `client.snapshot_all(scope)` and `client.watch_scope(scope)` (`ScopeWatch` / `AsyncScopeWatch`), plus `ScopeSnapshot.best_price()`, `lowest_price()`, `price()`, and denormalized `ScopeSnapshot.to_records()`.
- **50–300× faster raceday `ScopeSnapshot` operations:** Skip `_fold_odds_for_event` on status-unchanged `EventFrame`s, add `(event_id, market)` and `event_id` odds indexes for O(event quotes) `quotes()` and folding, and defer index metadata stamping to once per `ScopeSnapshot.merge()`.
- **O(1) trading & analytics helpers:** Added `active_entrants()`, `entrant_for()`, `market_for()`, `coverage_for()`, `exchange_market()`, `best_lay()`, `prices_by_source()`, `market_overround()`, and `Odds.spread`.
- **Streaming connect & EOF hardening:** Initial-connect retries now honor bounded `client.max_retries` for both retryable HTTP statuses (`503`/`429`) and `TransportError`s, and pre-sync clean EOF without provisional frames cleanly restarts up to `MAX_BOOTSTRAP_RESTARTS`.
- **Examples & contract sync:** Updated `examples/first_full_book.py` (`snapshot_all()`, `frames=("odds", "coverage")`, `book.full`) and synced `tests/contract/openapi.json` to CalVer `2026.12.24.3`.
