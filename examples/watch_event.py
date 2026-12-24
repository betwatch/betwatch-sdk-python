"""Snapshot one race and follow live odds. Ctrl+C to stop."""

from betwatch import Betwatch, OddsFrame

try:
    with Betwatch() as client:
        races = client.events.list(sport="thoroughbred", country="au")
        race = races.next_open or (races[0] if races else None)
        if race is None:
            raise SystemExit("No races found in the current event window")
        print(race.name, race.id, race.scheduled_start_at)
        with client.watch(race.id) as live:
            card = live.snapshot
            print(f"runners={len(card.entrants)} odds={len(card.odds)}")
            for frame in live:
                if isinstance(frame, OddsFrame):
                    price = (
                        frame.data.price if frame.data.price is not None else frame.data.best_back
                    )
                    if price is not None:
                        print(frame.data.source_id, price)
except KeyboardInterrupt:
    print("Stopped")
