from __future__ import annotations

import importlib.util
from pathlib import Path


def _firehose():
    path = Path(__file__).resolve().parents[1] / "examples" / "firehose.py"
    spec = importlib.util.spec_from_file_location("firehose_example", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_example_parses_its_scope_flags() -> None:
    args = _firehose().parse_args(["--sport", "thoroughbred", "--country", "au"])
    assert args.sport == ["thoroughbred"]
    assert args.country == ["au"]


def test_example_defaults_to_the_widest_scope() -> None:
    args = _firehose().parse_args([])
    assert args.sport is None
    assert args.country is None


def test_example_leaves_dedup_and_progress_to_the_sdk() -> None:
    """The example demonstrates the API; it does not reimplement it.

    Both of these were hand-rolled here and are now SDK features. If they come
    back, the example has started growing its own client again.
    """
    source = (Path(__file__).resolve().parents[1] / "examples" / "firehose.py").read_text()
    assert "ChangeTracker" in source
    assert "class _BootstrapProgress" not in source
    assert "_odds_delta" not in source


def test_first_full_book_example_scopes_one_sportsbet_win_day() -> None:
    path = Path(__file__).resolve().parents[1] / "examples" / "first_full_book.py"
    spec = importlib.util.spec_from_file_location("first_full_book_example", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    scope = module.day_scope(module.parse_args(["--date", "2026-10-30"]))
    assert (scope.sport, scope.source, scope.key) == (("greyhound",), ("sportsbet",), ("win",))
    assert (scope.start_from, scope.start_to) == ("2026-10-29T13:00:00Z", "2026-10-30T13:00:00Z")
    source = path.read_text()
    assert "first_full" in source and "ResyncRequired" in source


def test_firehose_prints_ordinary_odds_frame_without_verbose(monkeypatch, tmp_path, capsys) -> None:
    import httpx

    import betwatch

    firehose = _firehose()
    monkeypatch.chdir(tmp_path)

    snap_body = (
        b'{"stream":{"cursor":"cur_0","sport":["thoroughbred"]},'
        b'"events":[],"entrants":[],"odds":[],"coverage":[]}'
    )
    stream_body = (
        b'id: cur_0\nevent: ready\ndata: {"cursor":"cur_0"}\n\n'
        b'id: cur_1\nevent: odds\ndata: {"id":"odd_1","eventId":"evt_1","entrantId":"ent_1",'
        b'"key":"win","source":{"id":"sportsbet","name":"Sportsbet","kind":"bookmaker"},'
        b'"state":"available","price":3.5}\n\n'
        b'id: cur_2\nevent: odds\ndata: {"id":"odd_1","eventId":"evt_1","entrantId":"ent_1",'
        b'"key":"win","source":{"id":"sportsbet","name":"Sportsbet","kind":"bookmaker"},'
        b'"state":"available","price":3.5}\n\n'
    )
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if request.url.path == "/v2/events/snapshot":
            return httpx.Response(200, content=snap_body)
        if calls == 2:
            return httpx.Response(
                200, content=stream_body, headers={"content-type": "text/event-stream"}
            )
        raise KeyboardInterrupt

    orig_betwatch = betwatch.Betwatch

    def fake_betwatch(*args, **kwargs):
        return orig_betwatch(
            api_key="test_key_0001",
            base_url="http://localhost:8888",
            max_retries=0,
            transport=httpx.MockTransport(handler),
        )

    monkeypatch.setattr(firehose, "Betwatch", fake_betwatch)
    monkeypatch.setattr("betwatch._client.time.sleep", lambda _: None)
    try:
        firehose.main(["--sport", "thoroughbred"])
    except KeyboardInterrupt:
        pass

    out = capsys.readouterr().out
    odds_lines = [line for line in out.splitlines() if " odds sportsbet 3.5 " in line]
    assert len(odds_lines) == 1, out
