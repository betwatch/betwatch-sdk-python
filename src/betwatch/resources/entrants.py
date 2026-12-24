from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from typing import TYPE_CHECKING

from .._base_client import list_query, path_segment
from .._exceptions import FilterRequiredError
from ..types.entrant import Entrant, EntrantPage
from ..types.enums import EntrantIncludeFlag
from ._pagination import awalk, walk

if TYPE_CHECKING:
    from .._client import AsyncBetwatch, Betwatch


class Entrants:
    def __init__(self, client: Betwatch) -> None:
        self._client = client

    def list(
        self,
        *,
        event: Sequence[str] | str | None = None,
        competitor: Sequence[str] | str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> EntrantPage:
        """List entrants for one event, or every start for one competitor.

        Example: `client.entrants.list(event=event_id)`
        """
        if not (after or before) and not (event or competitor):
            raise FilterRequiredError(
                "entrants",
                "event or competitor",
                "client.entrants.list(event=event_id)",
            )
        return self._client._get(
            "/v2/entrants",
            list_query(
                event=event,
                competitor=competitor,
                after=after,
                before=before,
                limit=limit,
                include=include,
            ),
            EntrantPage,
        )

    def iter(
        self,
        *,
        event: Sequence[str] | str | None = None,
        competitor: Sequence[str] | str | None = None,
        limit: int | None = None,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> Iterator[Entrant]:
        """Walk every page of matching entrant rows.

        The cursor goes back to `/v2/entrants` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not event and not competitor:
            raise FilterRequiredError(
                "entrants",
                "event or competitor",
                "client.entrants.list(event=event_id)",
            )

        def fetch(after: str | None) -> EntrantPage:
            return self.list(
                event=event,
                competitor=competitor,
                limit=limit,
                include=include,
                after=after,
            )

        return walk(fetch)

    def retrieve(
        self,
        id: str,
        *,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> Entrant:
        return self._client._get(
            "/v2/entrants/" + path_segment(id), list_query(include=include), Entrant
        )


class AsyncEntrants:
    def __init__(self, client: AsyncBetwatch) -> None:
        self._client = client

    async def list(
        self,
        *,
        event: Sequence[str] | str | None = None,
        competitor: Sequence[str] | str | None = None,
        after: str | None = None,
        before: str | None = None,
        limit: int | None = None,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> EntrantPage:
        if not (after or before) and not (event or competitor):
            raise FilterRequiredError(
                "entrants",
                "event or competitor",
                "client.entrants.list(event=event_id)",
            )
        return await self._client._aget(
            "/v2/entrants",
            list_query(
                event=event,
                competitor=competitor,
                after=after,
                before=before,
                limit=limit,
                include=include,
            ),
            EntrantPage,
        )

    def iter(
        self,
        *,
        event: Sequence[str] | str | None = None,
        competitor: Sequence[str] | str | None = None,
        limit: int | None = None,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> AsyncIterator[Entrant]:
        """Walk every page of matching entrant rows.

        The cursor goes back to `/v2/entrants` and nowhere else — a cursor
        is only valid on the collection that issued it.
        """
        if not event and not competitor:
            raise FilterRequiredError(
                "entrants",
                "event or competitor",
                "client.entrants.list(event=event_id)",
            )

        async def fetch(after: str | None) -> EntrantPage:
            return await self.list(
                event=event,
                competitor=competitor,
                limit=limit,
                include=include,
                after=after,
            )

        return awalk(fetch)

    async def retrieve(
        self,
        id: str,
        *,
        include: Sequence[EntrantIncludeFlag] | EntrantIncludeFlag | None = None,
    ) -> Entrant:
        return await self._client._aget(
            "/v2/entrants/" + path_segment(id), list_query(include=include), Entrant
        )
