from src.screens import academic_master_view as view


def test_default_is_read_only(monkeypatch):
    monkeypatch.delenv("AM_WRITES_ENABLED", raising=False)
    assert view.writes_enabled() is False


def test_writes_only_when_explicitly_enabled(monkeypatch):
    monkeypatch.setenv("AM_WRITES_ENABLED", "1")
    assert view.writes_enabled() is True
    monkeypatch.setenv("AM_WRITES_ENABLED", "0")
    assert view.writes_enabled() is False
