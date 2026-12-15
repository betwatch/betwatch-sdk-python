from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from typing import TYPE_CHECKING

from .._base_client import list_query, path_segment
from .._exceptions import FilterRequiredError
from ..types.enums import OddsDepth, OddsIncludeFlag, RequestMarket, RequestSourceKind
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
        key: Sequence[RequestMarket] | RequestMarket | None = None,
        source: Sequence[str] | str | None = None,
        source_kind: Sequence[RequestSourceKind] | RequestSourceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> OddsPage:
        """List current odds. Requires event, entrant, meeting, or venue.

        Example: `client.odds.list(event=event_id, include="history")`
        """
        if not event and not entrant and not meeting and not venue:
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, or venue",
                "client.odds.list(event=event_id)",
            )
        return self._client._get(
            "/v2/odds",
            list_query(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                key=key,
                source=source,
                source_kind=source_kind,
                max_age=max_age,
                depth=depth,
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
        key: Sequence[RequestMarket] | RequestMarket | None = None,
        source: Sequence[str] | str | None = None,
        source_kind: Sequence[RequestSourceKind] | RequestSourceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> Iterator[Odds]:
        """Walk every page of matching odds rows.

        The cursor goes back to `/v2/odds` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not event and not entrant and not meeting and not venue:
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, or venue",
                "client.odds.list(event=event_id)",
            )

        def fetch(after: str | None) -> OddsPage:
            return self.list(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                key=key,
                source=source,
                source_kind=source_kind,
                max_age=max_age,
                depth=depth,
                limit=limit,
                include=include,
                after=after,
            )

        return walk(fetch)

    def retrieve(
        self,
        id: str,
        *,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
        depth: OddsDepth | None = None,
    ) -> Odds:
        return self._client._get(
            "/v2/odds/" + path_segment(id), list_query(include=include, depth=depth), Odds
        )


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
        key: Sequence[RequestMarket] | RequestMarket | None = None,
        source: Sequence[str] | str | None = None,
        source_kind: Sequence[RequestSourceKind] | RequestSourceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> OddsPage:
        if not event and not entrant and not meeting and not venue:
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, or venue",
                "client.odds.list(event=event_id)",
            )
        return await self._client._aget(
            "/v2/odds",
            list_query(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                key=key,
                source=source,
                source_kind=source_kind,
                max_age=max_age,
                depth=depth,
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
        key: Sequence[RequestMarket] | RequestMarket | None = None,
        source: Sequence[str] | str | None = None,
        source_kind: Sequence[RequestSourceKind] | RequestSourceKind | None = None,
        max_age: int | None = None,
        depth: OddsDepth | None = None,
        limit: int | None = None,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
    ) -> AsyncIterator[Odds]:
        """Walk every page of matching odds rows.

        The cursor goes back to `/v2/odds` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not event and not entrant and not meeting and not venue:
            raise FilterRequiredError(
                "odds",
                "event, entrant, meeting, or venue",
                "client.odds.list(event=event_id)",
            )

        async def fetch(after: str | None) -> OddsPage:
            return await self.list(
                event=event,
                entrant=entrant,
                meeting=meeting,
                venue=venue,
                key=key,
                source=source,
                source_kind=source_kind,
                max_age=max_age,
                depth=depth,
                limit=limit,
                include=include,
                after=after,
            )

        return awalk(fetch)

    async def retrieve(
        self,
        id: str,
        *,
        include: Sequence[OddsIncludeFlag] | OddsIncludeFlag | None = None,
        depth: OddsDepth | None = None,
    ) -> Odds:
        return await self._client._aget(
            "/v2/odds/" + path_segment(id), list_query(include=include, depth=depth), Odds
        )
