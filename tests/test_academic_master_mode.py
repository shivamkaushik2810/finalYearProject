from src.screens import academic_master_view as v


def test_writes_off_by_default(monkeypatch):
    monkeypatch.delenv("AM_WRITES_ENABLED", raising=False)
    assert v._writes_enabled() is False


def test_writes_on_only_with_1(monkeypatch):
    monkeypatch.setenv("AM_WRITES_ENABLED", "1")
    assert v._writes_enabled() is True
    monkeypatch.setenv("AM_WRITES_ENABLED", "0")
    assert v._writes_enabled() is False
