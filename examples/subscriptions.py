"""Live prices for the next few open races. Ctrl+C to stop."""

import asyncio

import betwatch
from betwatch import OddsFrame, RacingScope


async def main() -> None:
    api_key = None
    async with betwatch.AsyncBetwatch(api_key) as client:
        races = await client.events.list(sport="thoroughbred", country="au", limit=20)
        ids = [race.id for race in races.open][:5]
        if not ids and races:
            ids = [races[0].id]
        if not ids:
            raise SystemExit("No races found in the current event window")
        async with client.stream(RacingScope(event=ids), snapshot="full") as stream:
            async for frame in stream:
                if isinstance(frame, OddsFrame):
                    print(
                        frame.data.source_id,
                        frame.data.price if frame.data.price is not None else frame.data.best_back,
                    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped")
