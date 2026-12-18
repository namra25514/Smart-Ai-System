import pytest


@pytest.fixture(autouse=True)
def isolated_runtime_files(tmp_path, monkeypatch):
    """Keep statistics and learned rulebook entries from tests out of the real project folder."""
    monkeypatch.setenv("SMARTSUPPORT_INSIGHTS_PATH", str(tmp_path / "insights.db"))
    monkeypatch.setenv("SMARTSUPPORT_KB_CUSTOM", str(tmp_path / "kb_custom.json"))
