from __future__ import annotations

from collections.abc import AsyncIterator, Iterator, Sequence
from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from .._base_client import list_query
from ..types.enums import RequestSport
from ..types.runner import RaceRunners, RunnersPage
from ._pagination import awalk, walk

if TYPE_CHECKING:
    from .._client import AsyncBetwatch, Betwatch


def _runner_query(
    *, date: date | str | None, timezone: str | None, top: int | None, starts: int | None
) -> dict[str, Any]:
    return {
        "date": date if date is None or isinstance(date, str) else date.isoformat(),
        "timezone": timezone,
        "top": top,
        "starts": starts,
    }


class Runners:
    def __init__(self, client: Betwatch) -> None:
        self._client = client

    def list(
        self,
        *,
        date: date | str | None = None,
        timezone: str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        country: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        top: int | None = None,
        starts: int | None = None,
        max_age: int | None = None,
        after: str | None = None,
        limit: int | None = None,
    ) -> RunnersPage:
        """The shortest-priced runners in each race, in start-time order.

        `top=1` (the default) returns favourites, up to `top=4`, and `starts=5`
        adds each one's last five runs, up to ten. Pick a day with `date` and an
        IANA `timezone`, or use `start_from` and `start_to`. `max_age` ignores
        prices checked longer ago than that many seconds. Repeat every argument
        with `after`, or use `iter()`.
        """
        query = list_query(
            start_from=start_from,
            start_to=start_to,
            sport=sport,
            country=country,
            meeting=meeting,
            venue=venue,
            event=event,
            max_age=max_age,
            limit=limit,
            after=after,
        )
        return self._client._get(
            "/v2/runners",
            query | _runner_query(date=date, timezone=timezone, top=top, starts=starts),
            RunnersPage,
        )

    def iter(
        self,
        *,
        date: date | str | None = None,
        timezone: str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        country: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        top: int | None = None,
        starts: int | None = None,
        max_age: int | None = None,
        limit: int | None = None,
    ) -> Iterator[RaceRunners]:
        """Walk every matching race. `limit` is the page size, up to 100."""

        def fetch(after: str | None) -> RunnersPage:
            return self.list(
                date=date,
                timezone=timezone,
                start_from=start_from,
                start_to=start_to,
                sport=sport,
                country=country,
                meeting=meeting,
                venue=venue,
                event=event,
                top=top,
                starts=starts,
                max_age=max_age,
                limit=limit,
                after=after,
            )

        return walk(fetch)


class AsyncRunners:
    def __init__(self, client: AsyncBetwatch) -> None:
        self._client = client

    async def list(
        self,
        *,
        date: date | str | None = None,
        timezone: str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        country: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        top: int | None = None,
        starts: int | None = None,
        max_age: int | None = None,
        after: str | None = None,
        limit: int | None = None,
    ) -> RunnersPage:
        """The shortest-priced runners in each race, in start-time order.

        `top=1` (the default) returns favourites, up to `top=4`, and `starts=5`
        adds each one's last five runs, up to ten. Pick a day with `date` and an
        IANA `timezone`, or use `start_from` and `start_to`. `max_age` ignores
        prices checked longer ago than that many seconds. Repeat every argument
        with `after`, or use `iter()`.
        """
        query = list_query(
            start_from=start_from,
            start_to=start_to,
            sport=sport,
            country=country,
            meeting=meeting,
            venue=venue,
            event=event,
            max_age=max_age,
            limit=limit,
            after=after,
        )
        return await self._client._aget(
            "/v2/runners",
            query | _runner_query(date=date, timezone=timezone, top=top, starts=starts),
            RunnersPage,
        )

    def iter(
        self,
        *,
        date: date | str | None = None,
        timezone: str | None = None,
        start_from: datetime | str | None = None,
        start_to: datetime | str | None = None,
        sport: Sequence[RequestSport] | RequestSport | None = None,
        country: Sequence[str] | str | None = None,
        meeting: Sequence[str] | str | None = None,
        venue: Sequence[str] | str | None = None,
        event: Sequence[str] | str | None = None,
        top: int | None = None,
        starts: int | None = None,
        max_age: int | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[RaceRunners]:
        """Walk every matching race. `limit` is the page size, up to 100."""

        async def fetch(after: str | None) -> RunnersPage:
            return await self.list(
                date=date,
                timezone=timezone,
                start_from=start_from,
                start_to=start_to,
                sport=sport,
                country=country,
                meeting=meeting,
                venue=venue,
                event=event,
                top=top,
                starts=starts,
                max_age=max_age,
                limit=limit,
                after=after,
            )

        return awalk(fetch)
