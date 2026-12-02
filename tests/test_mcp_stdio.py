"""Regression: MCP stdio `initialize` must answer with a proper JSON-RPC response.

The dispatch already answers `initialize` at HEAD; these tests lock that in so a
future refactor cannot regress to silently returning None. They also pin the
version fallbacks: with a config carrying no version keys, every version
surface must report the canonical SOURCE_VERSION.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp_server import OpenClawMCPServer
from src.action_runtime import NullBackend
from src.openclaw import OpenClawEngine
from src.version import SOURCE_VERSION


@pytest.fixture()
def server(tmp_path, monkeypatch):
    # Run inside an empty dir so the watchdog scans nothing real, and use a
    # config without any version keys so every SOURCE_VERSION fallback fires.
    monkeypatch.chdir(tmp_path)
    config_path = tmp_path / "config.json"
    config_path.write_text(json.dumps({}), encoding="utf-8")
    engine = OpenClawEngine(
        config_file=config_path,
        backend=NullBackend(),
        audit_file=str(tmp_path / "audit.jsonl"),
    )
    return OpenClawMCPServer(engine=engine)


def _initialize_request():
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "openclaw-test", "version": "0"},
        },
    }


def test_initialize_returns_jsonrpc_result(server):
    response = server.handle_request(_initialize_request())
    assert response["jsonrpc"] == "2.0"
    assert response["id"] == 1
    result = response["result"]
    assert result["protocolVersion"] == "2024-11-05"
    assert result["serverInfo"]["name"] == "glaciereq-openclaw"
    # Falls back to the canonical source version when config carries none.
    assert result["serverInfo"]["version"] == SOURCE_VERSION


def test_initialized_notification_returns_none(server):
    # Notifications (no id) correctly get no reply; only requests do.
    assert (
        server.handle_request(
            {"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        is None
    )


def test_unknown_method_returns_method_not_found(server):
    response = server.handle_request(
        {"jsonrpc": "2.0", "id": 7, "method": "bogus/method"}
    )
    assert response["error"]["code"] == -32601


def test_missing_config_version_falls_back_to_source_version(server):
    assert server.engine.health()["version"] == SOURCE_VERSION
    assert server.engine.health()["agent_id"] == "openclaw-v3.2"
