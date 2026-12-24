from betwatch import Betwatch, RacingScope


def check(client: Betwatch) -> None:
    client.events.list(status="unknown")
    client.stream(RacingScope(market="win"), depth="deep")
