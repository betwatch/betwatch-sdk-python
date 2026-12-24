from datetime import UTC, datetime

from betwatch import Betwatch, RacingScope, Sports

RacingScope(
    sport=[Sports.THOROUGHBRED, Sports.GREYHOUND],
    country="au",
    market="win",
    start_from=datetime.now(UTC),
)


def check(client: Betwatch) -> None:
    client.events.list(status="open", include="enrichment")
    client.events.snapshot("evt_1", market="win", depth="top", include="firstFull")
    client.events.summary("evt_1", source_kind="bookmaker", market=["win", "place"])
