from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from datetime import datetime
from typing import TYPE_CHECKING

from .._base_client import list_query, path_segment
from ..types.enums import (
    EventIncludeFlag,
    IncludeFlag,
    OddsDepth,
    RequestDividendPool,
    RequestEventStatus,
    RequestMarket,
    RequestPriceKind,
    RequestSport,
    SummaryIncludeFlag,
)
from ..types.event import Event, EventPage
from ..types.snapshot import EventSnapshot
from ..types.summary import EventSummary
from ._pagination import awalk, walk

if TYPE_CHECKING:
    from .._client import AsyncBetwatch, Betwatch


def _event_list_query(
    *,
    sport: Sequence[RequestSport] | RequestSport | None,
    status: Sequence[RequestEventStatus] | RequestEventStatus | None,
    country: Sequence[str] | str | None,
    competition: Sequence[str] | str | None,
    meeting: Sequence[str] | str | None,
    event: Sequence[str] | str | None,
    venue: Sequence[str] | str | None,
    start_from: datetime | str | None,
    start_to: datetime | str | None,
    after: str | None,
    before: str | None,
    limit: int | None,
    include: Sequence[str] | str | None,
    pool: Sequence[str] | str | None = None,
) -> dict[str, object]:
    return list_query(
        sport=sport,
        status=status,
        country=country,
        competition=competition,
        meeting=meeting,
        event=event,
        venue=venue,
        start_from=start_from,
        start_to=start_to,
        after=after,
        before=before,
        limit=limit,
        include=include,
        pool=pool,
    )


class Events:
    def __init__(self, client: Betwatch) -> None:
        self._client = client

    def list(
        self,
        *,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        status: Sequence[RequestEventStatus] | RequestEventStatus | None = None,
        country: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> EventPage:
        """List events. `include` accepts `coverage`, `dividends`, and/or `firstFull`.

        Sends exactly the filters you pass. With no window the API starts five
        minutes ago, so a bare `limit=5` is the next few events; ask for history
        with `start_from`.

        Example: `client.events.list(sport="thoroughbred", country="au", status="open")`
        """
        return self._client._get(
            "/v2/events",
            _event_list_query(
                sport=sport,
                status=status,
                country=country,
                competition=competition,
                meeting=meeting,
                event=event,
                venue=venue,
                start_from=start_from,
                start_to=start_to,
                after=after,
                before=before,
                limit=limit,
                include=include,
                pool=pool,
            ),
            EventPage,
        )

    def iter(
        self,
        *,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        status: Sequence[RequestEventStatus] | RequestEventStatus | None = None,
        country: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        limit: int | None = None,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> Iterator[Event]:
        """Walk every page of matching events.

        A cursor belongs to the collection that issued it, so `next` only ever
        goes back to `/v2/events`.
        """

        def fetch(after: str | None) -> EventPage:
            return self.list(
                sport=sport,
                status=status,
                country=country,
                competition=competition,
                meeting=meeting,
                event=event,
                venue=venue,
                start_from=start_from,
                start_to=start_to,
                limit=limit,
                include=include,
                pool=pool,
                after=after,
            )

        return walk(fetch)

    def retrieve(
        self,
        id: str,
        *,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> Event:
        """Fetch one event by public id (`evt_...`)."""
        return self._client._get(
            "/v2/events/" + path_segment(id), list_query(include=include, pool=pool), Event
        )

    def snapshot(
        self,
        id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> EventSnapshot:
        """Read one event's full card, canonical markets, odds, coverage, and stream handoff.

        Always returns a non-nullable `stream` continuation for `client.follow(snapshot)`.
        `resync_token` waives the charge for a re-snapshot after a merge resync.
        `rollup` joins exchange offers smaller than that amount (GBP for Betfair) to
        the next price; `client.follow(snapshot)` keeps it.
        """
        return self._client._get(
            f"/v2/events/{path_segment(id)}/snapshot",
            {
                **list_query(
                    source=source,
                    market=market,
                    outcome=outcome,
                    market_kind=market_kind,
                    main_only=main_only,
                    depth=depth,
                    rollup=rollup,
                    pool=pool,
                    include=include,
                ),
                "resyncToken": resync_token,
            },
            EventSnapshot,
        )

    def summary(
        self,
        id: str,
        *,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        max_age: int | None = None,
        rollup: float | None = None,
        include: Sequence[SummaryIncludeFlag] | SummaryIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> EventSummary:
        """Read a compact point-in-time price comparison (`GET /v2/events/{id}/summary`).

        Returns per-runner/per-outcome best price, `best_source_ids` (including ties),
        median, `source_count`, and check timestamps for open available quotes
        checked within `max_age` seconds (server default 120; pass `0` to disable).
        """
        return self._client._get(
            f"/v2/events/{path_segment(id)}/summary",
            list_query(
                source=source,
                kind=kind,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                max_age=max_age,
                rollup=rollup,
                include=include,
                pool=pool,
            ),
            EventSummary,
        )


class AsyncEvents:
    def __init__(self, client: AsyncBetwatch) -> None:
        self._client = client

    async def list(
        self,
        *,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        status: Sequence[RequestEventStatus] | RequestEventStatus | None = None,
        country: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> EventPage:
        return await self._client._aget(
            "/v2/events",
            _event_list_query(
                sport=sport,
                status=status,
                country=country,
                competition=competition,
                meeting=meeting,
                event=event,
                venue=venue,
                start_from=start_from,
                start_to=start_to,
                after=after,
                before=before,
                limit=limit,
                include=include,
                pool=pool,
            ),
            EventPage,
        )

    def iter(
        self,
        *,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        status: Sequence[RequestEventStatus] | RequestEventStatus | None = None,
        country: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        limit: int | None = None,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> AsyncIterator[Event]:
        """Walk every page of matching events.

        A cursor belongs to the collection that issued it, so `next` only ever
        goes back to `/v2/events`.
        """

        async def fetch(after: str | None) -> EventPage:
            return await self.list(
                sport=sport,
                status=status,
                country=country,
                competition=competition,
                meeting=meeting,
                event=event,
                venue=venue,
                start_from=start_from,
                start_to=start_to,
                limit=limit,
                include=include,
                pool=pool,
                after=after,
            )

        return awalk(fetch)

    async def retrieve(
        self,
        id: str,
        *,
        include: Sequence[EventIncludeFlag] | EventIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> Event:
        return await self._client._aget(
            "/v2/events/" + path_segment(id), list_query(include=include, pool=pool), Event
        )

    async def snapshot(
        self,
        id: str,
        *,
        source: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
        include: Sequence[IncludeFlag] | IncludeFlag | None = None,
        resync_token: str | None = None,
    ) -> EventSnapshot:
        """Read one event's full card, canonical markets, odds, coverage, and stream handoff."""
        return await self._client._aget(
            f"/v2/events/{path_segment(id)}/snapshot",
            {
                **list_query(
                    source=source,
                    market=market,
                    outcome=outcome,
                    market_kind=market_kind,
                    main_only=main_only,
                    depth=depth,
                    rollup=rollup,
                    pool=pool,
                    include=include,
                ),
                "resyncToken": resync_token,
            },
            EventSnapshot,
        )

    async def summary(
        self,
        id: str,
        *,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        max_age: int | None = None,
        rollup: float | None = None,
        include: Sequence[SummaryIncludeFlag] | SummaryIncludeFlag | None = None,
        pool: Sequence[RequestDividendPool] | RequestDividendPool | None = None,
    ) -> EventSummary:
        """Read a compact point-in-time price comparison (`GET /v2/events/{id}/summary`)."""
        return await self._client._aget(
            f"/v2/events/{path_segment(id)}/summary",
            list_query(
                source=source,
                kind=kind,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                max_age=max_age,
                rollup=rollup,
                include=include,
                pool=pool,
            ),
            EventSummary,
        )
