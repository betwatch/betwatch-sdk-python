from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from typing import TYPE_CHECKING

from .._base_client import list_query
from .._exceptions import FilterRequiredError
from ..types.enums import OddsDepth, OddsIncludeFlag, RequestMarket, RequestPriceKind
from ..types.odds import Odds, OddsPage
from ._pagination import awalk, walk

if TYPE_CHECKING:
    from .._client import AsyncBetwatch, Betwatch


class OddsResource:
    def __init__(self, client: Betwatch) -> None:
        self._client = client

    def list(
        self,
        *,
        event: Sequence[str] | str | None = None,
        entrant: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> OddsPage:
        """List quotes. Requires event, entrant, meeting, venue, or competition (or a page cursor).

        Single-quote lookups pass the natural key filters:
        `client.odds.list(event=event_id, market="win", entrant=entrant_id, source="sportsbet")`

        `rollup` joins exchange offers smaller than that amount (GBP for Betfair) to
        the next price, so an open quote can have no back or lay.
        """
        if not (after or before) and not (event or entrant or meeting or venue or competition):
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, venue, or competition",
                "client.odds.list(event=event_id)",
            )
        return self._client._get(
            "/v2/odds",
            list_query(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                competition=competition,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                source=source,
                kind=kind,
                max_age=max_age,
                depth=depth,
                rollup=rollup,
                after=after,
                before=before,
                limit=limit,
                include=include,
            ),
            OddsPage,
        )

    def iter(
        self,
        *,
        event: Sequence[str] | str | None = None,
        entrant: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> Iterator[Odds]:
        """Walk every page of matching odds rows.

        The cursor goes back to `/v2/odds` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not (event or entrant or meeting or venue or competition):
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, venue, or competition",
                "client.odds.list(event=event_id)",
            )

        def fetch(after: str | None) -> OddsPage:
            return self.list(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                competition=competition,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                source=source,
                kind=kind,
                max_age=max_age,
                depth=depth,
                rollup=rollup,
                limit=limit,
                include=include,
                after=after,
            )

        return walk(fetch)


class AsyncOddsResource:
    def __init__(self, client: AsyncBetwatch) -> None:
        self._client = client

    async def list(
        self,
        *,
        event: Sequence[str] | str | None = None,
        entrant: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> OddsPage:
        if not (after or before) and not (event or entrant or meeting or venue or competition):
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, venue, or competition",
                "client.odds.list(event=event_id)",
            )
        return await self._client._aget(
            "/v2/odds",
            list_query(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                competition=competition,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                source=source,
                kind=kind,
                max_age=max_age,
                depth=depth,
                rollup=rollup,
                after=after,
                before=before,
                limit=limit,
                include=include,
            ),
            OddsPage,
        )

    def iter(
        self,
        *,
        event: Sequence[str] | str | None = None,
        entrant: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        competition: Sequence[str] | str | None = None,
        market: Sequence[RequestMarket] | RequestMarket | None = None,
        outcome: Sequence[str] | str | None = None,
        market_kind: Sequence[str] | str | None = None,
        main_only: bool | None = None,
        source: Sequence[str] | str | None = None,
        kind: Sequence[RequestPriceKind] | RequestPriceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        rollup: float | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> AsyncIterator[Odds]:
        """Walk every page of matching odds rows.

        The cursor goes back to `/v2/odds` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not (event or entrant or meeting or venue or competition):
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, venue, or competition",
                "client.odds.list(event=event_id)",
            )

        async def fetch(after: str | None) -> OddsPage:
            return await self.list(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                competition=competition,
                market=market,
                outcome=outcome,
                market_kind=market_kind,
                main_only=main_only,
                source=source,
                kind=kind,
                max_age=max_age,
                depth=depth,
                rollup=rollup,
                limit=limit,
                include=include,
                after=after,
            )

        return awalk(fetch)
