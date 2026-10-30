from datetime import date

import pytest

from cse.types import Record


@pytest.fixture
def records() -> list[Record]:
    return [
        Record(id="T-1", source="tickets", text="Login timeout raised to 30s after outage",
               date=date(2026, 10, 1), author_role="lead_engineer", kind="incident", topic="login-timeout"),
        Record(id="T-2", source="tickets", text="Dark mode toggle misaligned on settings page",
               date=date(2026, 9, 1), author_role="engineer", kind="bug", topic="dark-mode"),
        Record(id="D-1", source="docs", text="Login timeout is 10s by default",
               date=date(2025, 3, 1), author_role="pm", kind="doc", topic="login-timeout"),
        Record(id="D-2", source="docs", text="Billing runs nightly at 02:00 UTC",
               date=date(2026, 1, 5), kind="doc", topic="billing"),
    ]


@pytest.fixture(autouse=True)
def isolated_mcp_registry(tmp_path, monkeypatch):
    # Owner-configured live sources must never be connected by unit tests.
    monkeypatch.setenv("CSE_MCP_SOURCES_FILE", str(tmp_path / "mcp_sources.json"))
