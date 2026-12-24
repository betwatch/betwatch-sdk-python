from datetime import UTC, datetime

from betwatch import Betwatch, RacingScope, Sports

RacingScope(
    sport=[Sports.THOROUGHBRED, Sports.GREYHOUND],
    country="au",
    market="win",
    main_only=True,
    start_from=datetime.now(UTC),
)


def check(client: Betwatch) -> None:
    client.events.list(status="open", include="dividends")
    client.events.snapshot("evt_1", market="win", depth="top", include="firstFull", main_only=True)
    client.events.summary("evt_1", kind="fixed", market=["win", "place"])
    client.sources.list(region="gb", kind="bookmaker", pricing_group="entain")
