# Betwatch Python SDK

[![PyPI - Version](https://img.shields.io/pypi/v/betwatch.svg)](https://pypi.org/project/betwatch)
[![PyPI - Python Version](https://img.shields.io/pypi/pyversions/betwatch.svg)](https://pypi.org/project/betwatch)

Live Australian and New Zealand racing odds in Python: every race, every
runner, and the current price from every bookmaker, tote and exchange Betwatch
tracks, with a stream of changes as they happen.

```python
from betwatch import Betwatch

with Betwatch() as client:
    race = client.events.list(sport="thoroughbred", country="au", status="open").next_open
    card = client.events.snapshot(race.id)
    for runner in card.entrants:
        print(runner.number, runner.name, card.best_price(runner))
```

> **Beta.** This client targets the Betwatch Racing API `/v2` and is in public
> beta. Pin the exact version; minor details may change before the stable
> release. Versions after `2.0.0b10` are release dates: `2026.12.24b1` means
> the first beta released on 24 December 2026. The `1.x`
> GraphQL client (`get_races`) is a different API and is not compatible.

## Install

```console
pip install --pre betwatch
```

`--pre` selects the beta. Pin the version you tested against, for example
`betwatch==2026.12.30b1`.

Python 3.11+. The only dependencies are `httpx`, `msgspec`, and `zstandard`
(for `zstd` compression on REST and SSE out of the box).
`pip install "betwatch[pandas]"` adds pandas for `to_records()` users.

## Authenticate

Create a key at [Account → API](https://beta.betwatch.com/account/api). The key
is shown once, so store it somewhere safe, then export it:

```console
export BETWATCH_API_KEY=bw_...
```

`Betwatch()` reads it from the environment, or pass `Betwatch(api_key=...)`.
The client talks to `https://api-beta.betwatch.com` unless you set
`BETWATCH_API_URL` or `base_url=`.

## The model

| Betwatch | Means |
|---|---|
| **Event** | One race (`event.racing`) or sports fixture (`event.fixture`). `client.events` |
| **Entrant / Participant** | A runner in a race (`card.entrants`) or team/player in a fixture (`card.participants`) |
| **Market** | One canonical market (`card.markets`, e.g. `"win"`, `"place"`, or a sports market spec) |
| **Odds** | One source's quote keyed naturally by `(event_id, market, selection, source_id)`. `card.odds` |
| **Source** | A bookmaker, tote or exchange (`client.sources.list()`), carrying `brand`, `region`, `currency`, `pricing_group`, and `capabilities` |
| **Meeting / Venue** | A day's racing at a track / the track itself |

Every response is a typed object with snake_case attributes, so your editor
completes `race.scheduled_start_at`, `runner.racing.barrier`, and
`quote.source_id`. Closed vocabularies are `Literal` types:
`race.status == "resulted"` is a type error because the public word is `"final"`.

## Common tasks

### Today's races

```python
races = client.events.list(sport="thoroughbred", country="au", limit=20)
for race in races:
    print(race.scheduled_start_at, race.name, race.status)

open_now = client.events.list(sport=["thoroughbred", "greyhound"], status=["open", "in_progress"])
```

With no time window you get races from a few minutes ago onwards. Pass
`start_from=` / `start_to=` for history or a later day.

### Prices for one race

```python
card = client.events.snapshot(race.id)

runner = card.entrants[0]
card.best_price(runner)              # highest tradable win price across sources
card.price(runner, "sportsbet")      # one source
card.quotes(runner, market="place")  # every tradable place quote
```

Quotes carry `kind` (`"fixed"`, `"tote"`, or `"exchange"`) and have no synthetic
ID — every quote's natural key is `quote.natural_key`
(`(event_id, market, entrant_id or outcome_key, source_id)`). One status, one
rule: `quote.status` is `"open"`, `"suspended"`, `"withdrawn"`, or `"settled"`,
and `quote.price` (or `quote.exchange.back`/`lay`) is present **only** when
`quote.status == "open"`; retained non-tradable fixed/tote prices live in
`quote.last_price`. Scratched runners carry `runner.racing.scratched_at` and the
late-scratching / UK Rule 4 `runner.racing.deduction`. Race facts (`race_class`,
`surface`, `places_paid`, `prize_money`) live directly on `event.racing`,
dividends are opt-in via `include="dividends"` (`event.dividends`), and static
runner profile & editorial notes are opt-in via `include="profile"`
(`entrant.profile`) and `include="notes"` (`entrant.notes`).

Zero-wire-cost local formatters and margin helpers are built in:
`to_american(3.2)`, `to_fractional(3.2)`, `implied_prob(3.2)`,
`overround([1.91, 1.91])`, and `devig([1.3, 4.0], method="power")`.

### Betfair results, tuple ladders, and price history (API 2026.12.24.2)

Exchange quotes carry `quote.exchange` (`ExchangeRunner`) with `(price, size)`
tuple ladders in `back` and `lay`, runner `matched` in major units of
`coverage.exchange.currency`, and grouped `sp` (`actual`, `near`, `far`, `back`,
`lay`). Convenience properties `quote.best_back`, `quote.best_back_size`,
`quote.best_lay`, `quote.best_lay_size`, and `quote.last_traded` read top-of-book
with zero extra wire fields. Market-level Betfair metadata (`market_id`,
`status`, `in_play`, `currency`, `matched`, `bsp_market`, `bsp_reconciled`,
etc.) lives once per market on `coverage.exchange` (`ExchangeMarket`).

Use REST with `include="history"` (or `include="settled"`) after settlement:

```python
for row in client.odds.iter(event=race.id, source="betfair", include="history"):
    book = row.exchange
    if book is not None:
        print(row.entrant_id, row.market, book.sp.actual if book.sp else None, book.matched)
        print(book.back_history, book.lay_history, book.last_history)
```

Stream replay covers up to 30 minutes (`resync` or `409 cursor_expired` may
arrive sooner under peak load). Start a fresh REST snapshot after expiry.

For bookmaker links and Apollo race IDs, read `client.events.retrieve(race.id).links`.
Each link has a `source_id`, optional `url` and a list of `external_ids`.

### Compact comparisons and recent form

```python
summary = client.events.summary(
    race.id, kind="fixed", market=["win", "place"], max_age=120
)
for runner in summary.summary:
    for price in runner.prices:
        print(runner.name, price.market, price.kind, price.best, price.median, price.source_count)
        print(price.best_source_ids)  # sorted source IDs including ties

form = client.competitors.form(competitor_id, limit=10)
for run in form:
    print(run.scheduled_start_at, run.venue, run.distance_meters, run.finish, run.field_size)
# Or walk the retained history, newest first:
for run in client.competitors.iter_form(competitor_id):
    print(run.event_id, run.finish)
```

`events.summary()` (`GET /v2/events/{id}/summary`) returns compact per-selection
comparisons without minting a stream cursor; pass `max_age=0` to disable the age
filter. `events.snapshot()` (`GET /v2/events/{id}/snapshot`) always returns a
streamable `EventSnapshot` with a non-nullable `stream` continuation.

For single-quote REST lookups, filter `client.odds.list()` by natural key:
`client.odds.list(event=race.id, market="win", entrant=runner.id, source="sportsbet", include="settled")`.
Pagination accepts `after`/`before` both alone and with identical filters.
Use `include="dividends"` (with optional `pool=["win", "place"]`),
`include="profile"`, `include="notes"`, and `include="firstFull"` when you want
historical first-full book cards on REST. Filter `/v2/sources` by `region=`,
`kind=`, or `pricing_group=`, and pass `main_only=True` to restrict snapshots
and streams to main markets/lines.

### Favourites and their recent runs

`client.runners` ranks each race by median fixed win price. This lists a day's
favourites with their last five runs:

```python
for race in client.runners.iter(
    date="2026-12-31", timezone="Australia/Brisbane", sport="greyhound", starts=5
):
    if not race.runners:
        print(race.name, race.unavailable.reason if race.unavailable else "no price")
    for runner in race.runners:
        print(race.name, runner.name, runner.price, [run.finish for run in runner.starts])
```

Pass `top=2` to `top=4` for more runners per race. Runners tied on price share a
`rank` and are all returned. Each request costs 1 unit per 10 races, plus 1 per
10 runners with `starts`.

`client.competitors.form()` has the full detail. Every plan can read a runner's
10 most recent starts. `form.history_limited` says when the plan hides older
ones, and `form.reported_runs` lists runs that only bookmakers' form guides
report. `iter_form()` yields starts only, so read `reported_runs` from `form()`.

### Is a source's card fully priced?

With `include="coverage"` (or on any snapshot and on the stream's `coverage`
frames), each source's coverage row carries a `book`, plus optional `each_way`,
`terms` (`bog`, `nrnb`, `extra_places`, `sp_available`), and `exchange`:

```python
card = client.events.snapshot(race.id, include="firstFull")
for row in card.coverage:
    book = row.book
    if book is None:
        continue
    print(row.source_id, row.market, row.status, f"{book.priced}/{book.active}", book.full)
    if book.first_full:                  # opt-in on REST; emitted once on SSE
        print(book.full_at, {p.entrant_id: p.price for p in book.first_full})
```

- `row.status` is `"open"`, `"suspended"`, or `"closed"` (`CoverageStatuses`).
- `book.full` is `True` when every active entrant has a live price.
- `book.first_full` is omitted by default on REST (`include="firstFull"` opts in)
  and emitted once on SSE when `full_at` first appears. `card.apply(frame)`
  preserves already-captured `first_full` across subsequent `CoverageFrame` updates.

### Live prices

Take a snapshot, then follow it. The snapshot carries the exact stream position
it was read at, so nothing that changes in between is missed. SDK streams
default to `depth="top"` (top-of-book exchange offers); pass `depth="full"` for
complete Betfair ladders:

```python
from betwatch import OddsFrame

card = client.events.snapshot(race.id)
with client.follow(card) as live:
    for frame in live:
        if isinstance(frame, OddsFrame):
            print(frame.data.source_id, frame.data.selection, frame.data.price or frame.data.best_back)
```

The best Betfair price is sometimes backed by a few pence. Pass `rollup` to a
snapshot, `watch()`, `watch_scope()` or `stream()` with the smallest offer worth
quoting, in GBP, and smaller offers join the next price, as on Betfair's site.
`follow()` keeps the snapshot's `rollup`, so take a new snapshot to change it. An
open quote can then have no back or lay.

```python
rate = client.sources.list(source="betfair")[0].exchange_rates.get("AUD")
if rate:
    card = client.events.snapshot(race.id, rollup=round(5 / rate, 2))  # A$5 or more
```

Betfair sizes and matched amounts are in GBP. Multiply them by `exchange_rates`
to convert. `source.status` is `degraded` when Betwatch still follows a source but
its price checks are failing or stale, so its prices may lag.

To keep the card itself current, apply each frame to it.
`card.apply(frame)` enforces monotonic `rev` fencing against stale replay
frames, preserves `entrant.profile`, `entrant.notes`, and
`coverage.book.first_full`, handles `MarketFrame`, and applies domain-aware
`event.status` folding:

```python
with client.follow(card) as live:
    for frame in live:
        if card.apply(frame):
            print(card.best_price(card.entrants[0]))
```

`client.watch(race.id)` does the snapshot and the follow in one call, and takes
a fresh snapshot by itself if the server ever asks for one. Pass `on_resync=`
to be notified with the replacement `EventSnapshot` whenever that happens.

### Live results, frame filters, and `zstd` compression

Stream `event` frames carry `scheduled_start_at`, `actual_start_at`, and
`result` (`EventResult`) when placings arrive or change; `card.apply(frame)`
replaces `card.event.result` when present and preserves the existing result on
status-only frames.

To receive only a subset of data frames (without receiving odds ticks, for
example), pass `frames=` (`"event"`, `"market"`, `"entrant"`, `"odds"`,
`"coverage"`) to `stream()`, `follow()`, or `watch()`:

```python
with client.stream(scope, frames=("event", "entrant")) as live:
    for frame in live:
        ...
```

REST requests advertise `Accept-Encoding: zstd, gzip`, and streams default to
`compress="zstd"` (`stream_compression="zstd"` on `Betwatch`/`AsyncBetwatch`).
Override per stream or client with `compress="gzip"`, or pass `compress=None`
to let the server choose. The API refuses requests that do not accept
compression with `406` (`CompressionRequiredError`), so keep the
`Accept-Encoding` header if you put a proxy in between. The server can still
send an uncompressed stream when it is busy; the SDK reads both.

### A whole raceday on one connection

Stream frames are not metered, so one filtered stream is both the cheapest and
the fastest way to stay current. Polling costs quota on every call.

```python
from betwatch import RacingScope

scope = RacingScope(sport="thoroughbred", country="au", market="win")
with client.watch_scope(scope) as live:    # snapshots all pages + auto-resyncs
    snap = live.snapshot
    for frame in live:
        snap.apply(frame)
```

Or page explicitly while already streaming (every page shares the first page's
stream position):

```python
snap = client.snapshot(scope, limit=10)    # first page of races, plus their prices
with client.follow(snap) as live:          # live within seconds
    page = snap
    while page.next:                       # read and merge the rest of the day while streaming
        page = client.snapshot_page(after=page.next)
        snap.merge(page)
    for frame in live:
        snap.apply(frame)
```

Every page shares the first page's stream position, so races you read later
still replay anything that changed while you were reading them.

`snap.stream.url` is the same follow request as a ready-made `/v2/stream`
path and query (cursor and `snapshot=none` set), for clients other than this
SDK. `client.follow(snap)` sends it for you.

Within one race a price frame always arrives before the coverage frame whose
`book` it completed. The first coverage frame with `book.full == True`
therefore means you already hold every price in that book.
[`examples/first_full_book.py`](examples/first_full_book.py) uses this to
record the first full Sportsbet win card for every greyhound race in a day,
and reads `book.first_full` from a snapshot for races that filled before it
attached.

### Resume after a restart

Persist the stream's continuation and follow it again later. It carries the
position and the filters that produced it:

```python
from pathlib import Path
from betwatch import StreamContinuation

Path("position.json").write_bytes(live.continuation.to_json())

position = StreamContinuation.from_json(Path("position.json").read_bytes())
with client.follow(position) as live:
    ...
```

If the position is too old to resume, the stream raises `ResyncRequired`; take
a new snapshot and follow that (pass `resync_token=err.resync_token` when it
has one, and that snapshot is not charged). `client.watch()` does this for
you. Trainer, rider and owner merges do not cause a resync; they arrive as
ordinary `entrant` frames.

### Every page of a collection

```python
for venue in client.venues.iter(country="au"):
    print(venue.name)
```

`list()` returns one page; `iter()` follows every page for you.

### pandas

```python
import pandas as pd

df = pd.DataFrame.from_records(card.to_records())  # one row per quote, with runner names
```

### Async

`AsyncBetwatch` has the same methods, awaited:

```python
from betwatch import AsyncBetwatch

async with AsyncBetwatch() as client:
    card = await client.events.snapshot(race_id)
    async with client.watch(race_id) as live:
        async for frame in live:
            ...
```

## Errors, retries and limits

Every API error raises a typed exception carrying the problem's stable `code`,
a human `detail`, and the `request_id` / `trace_id` to quote to support:

```python
import time
from betwatch import NotFoundError, QuotaExceededError, RateLimitError

try:
    card = client.events.snapshot(race_id)
except RateLimitError as err:            # per-minute window; worth waiting out
    time.sleep(err.retry_after or 1)
except QuotaExceededError as err:        # monthly quota; resets in days, not seconds
    print("quota resets", err.rate_limit.monthly_reset)
except NotFoundError:
    ...
```

- The client retries rate limits and transient server errors twice by default
  (`Betwatch(max_retries=...)`) and never retries an error that cannot succeed.
- Streams reconnect by themselves after a dropped connection, from the last
  frame they delivered.
- `client.rate_limit` shows the per-minute and monthly budget from the last
  response.
- Too many concurrent streams raises `StreamLimitError`; a key used from an IP
  outside its allow-list raises `IPNotAllowedError`.

## Upgrades

The API only grows. New fields are ignored, new stream frame types arrive as
`UnknownFrame`, and a new vocabulary value (a new sport, odds state, or source
kind) decodes as `"unknown"` instead of failing, so an older SDK keeps working
against a newer API.

## Benchmarks

`2.0.0b4` against the `1.x` GraphQL client (`betwatch==1.7.4`), measured with
the published SDK code on 28 October 2026. Both clients ran on the same
machine at the same time with production keys.

### Live odds

Both SDKs streamed every race for 15 minutes (21:11–21:26 AEDT, evening
thoroughbred, harness and greyhound meetings): `client.follow()` on one
connection for 2.x, and `subscribe_bookmaker_updates("")` for 1.x. Each price
was timestamped when the SDK handed it to user code. A move is one
bookmaker's win price on one runner changing from one value to another. A move
was paired when it happened exactly once on each stream within two minutes.

How far ahead 2.x delivered the same price move, by time to the advertised
jump:

| Time to jump | Moves | Average ahead | Median ahead |
|---|---:|---:|---:|
| 30+ min | 57 | 19.2 s | 11.1 s |
| 10–30 min | 242 | 13.3 s | 7.2 s |
| 5–10 min | 957 | 12.1 s | 9.1 s |
| 2–5 min | 1,910 | 9.3 s | 7.2 s |
| 0–2 min | 1,044 | 10.5 s | 7.8 s |
| Past advertised start | 510 | 12.6 s | 7.9 s |
| **All** | **4,720** | **10.8 s** | **7.9 s** |

"Ahead" is signed: the averages include the moves where 1.x was first.

| Over the same 15 minutes | 1.x | 2.x |
|---|---:|---:|
| Win-price changes on the same 55 races and 46 bookmakers | 9,299 | 13,005 |
| Price updates delivered, all races | 33,722 (win only) | 72,454 (win, place and early markets) |
| Sources | 53 | 76 |
| Connections | 1 websocket | 1 SSE stream |

### Library and key paths

| Path | 1.x | 2.x |
|---|---:|---:|
| `import betwatch` | 235 ms | 87 ms |
| Installed dependencies | 22 packages, 16 MB | 9 packages, 2.6 MB |
| Today's races, no prices (p50 of 5) | 4.17 s for 416 races | 1.03 s for 215 races |
| One race card with every price (p50 / p95 of 30) | 0.72 s / 1.88 s, 367 prices | 0.44 s / 0.75 s, 1,064 prices |
| Decode one race card, JSON bytes to typed objects | 3.96 ms (85 KB) | 0.72 ms (394 KB) |
| Decode the 15 minute live stream above | 31.6 µs per price | 5.1 µs per price |
| Live stream decode rate, one core | 32,000 prices/s | 196,000 prices/s |

- **Race card:** `client.get_race(id, RaceProjection(markets=True,
  place_markets=True, betfair=True))` against `client.events.snapshot(id)`, on
  the next 10 races to jump, three times each.
- **Decode:** the best of several replays of the payloads each SDK received
  above. 1.x is `json.loads` plus `typedload`. 2.x is the SSE parser plus
  [msgspec](https://jcristharif.com/msgspec/) structs.
- **Network:** request times include the network from a client in Oregon, US.
  Both APIs are behind the same CDN edge, so both pay the same round trip.
  From Australia they are lower.

## More

- [Racing API documentation](https://beta.betwatch.com/docs/api/): streaming,
  limits, errors and every endpoint.
- [Examples](examples): races, race prices, live subscriptions, a whole-day
  firehose, the first full card per race (`examples/first_full_book.py`), and
  a terminal raceday grid (`examples/tui.py`).
- [Changelog](CHANGELOG.md)
- Issues: [github.com/betwatch/betwatch-sdk-python/issues](https://github.com/betwatch/betwatch-sdk-python/issues)

Working on the SDK itself? See [CONTRIBUTING.md](CONTRIBUTING.md).
