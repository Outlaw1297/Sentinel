import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bot_backend import FrostguardBackend
from frostguard_bridge import start_bot, stop_bot


def _config(channel: str) -> dict:
    return {
        "bot_provider": "frostguard",
        "frostguard_channel": channel,
        "frostguard_bridge_mode": "localhost",
        "frostguard_workspace": "",
    }


def test_nightly_dev_start_uses_local_api(monkeypatch):
    calls = []

    def _request(method, workspace_id, port, path, timeout=8.0):
        calls.append((method, path, workspace_id, timeout))
        if method == "GET":
            return {"ok": True, "statusCode": 200, "data": {"ok": True, "botRunning": False}, "transport": "api"}
        return {
            "ok": True,
            "statusCode": 200,
            "data": {"ok": True, "botRunning": True, "message": "started"},
            "transport": "api",
        }

    monkeypatch.setattr("frostguard_bridge.api_request", _request)
    monkeypatch.setattr(
        "frostguard_bridge.resolve_bridge_endpoint",
        lambda _config: {"identity": "abc", "port": 22728, "chatId": "99"},
    )
    monkeypatch.setattr("frostguard_bridge.post_command", lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("telegram")))

    result = start_bot(_config("nightly_dev"))
    assert result["ok"] is True
    assert result["transport"] == "api"
    assert result["message"] == "started"
    assert calls[0][0:2] == ("GET", "/api/v1/status")
    assert calls[1] == ("POST", "/api/v1/bot/start", "abc", 8.0)


def test_nightly_dev_without_api_uses_telegram(monkeypatch):
    monkeypatch.setattr(
        "frostguard_bridge.api_request",
        lambda *args, **kwargs: {"ok": False, "statusCode": 404, "error": "HTTP 404", "transport": "api"},
    )
    monkeypatch.setattr(
        "frostguard_bridge.resolve_bridge_endpoint",
        lambda _config: {"identity": "abc", "port": 22728, "chatId": "99"},
    )
    monkeypatch.setattr(
        "frostguard_bridge.fetch_pid",
        lambda *args, **kwargs: {"ok": True, "pid": 5, "workspaceId": "abc"},
    )
    posted = {}

    def _post(workspace_id, port, chat_id, text, timeout=8.0):
        posted["text"] = text
        posted["chatId"] = chat_id
        return {"ok": True, "statusCode": 200}

    monkeypatch.setattr("frostguard_bridge.post_command", _post)
    result = start_bot(_config("nightly_dev"))
    assert result["ok"] is True
    assert result["transport"] == "telegram"
    assert posted["text"] == "/startbot"
    assert posted["chatId"] == "99"


def test_stable_and_nightly_keep_telegram(monkeypatch):
    def _no_api(*args, **kwargs):
        raise AssertionError("stable and nightly must not call /api/v1")

    monkeypatch.setattr("frostguard_bridge.api_request", _no_api)
    monkeypatch.setattr(
        "frostguard_bridge.resolve_bridge_endpoint",
        lambda _config: {"identity": "abc", "port": 21000, "chatId": "7"},
    )
    monkeypatch.setattr(
        "frostguard_bridge.fetch_pid",
        lambda *args, **kwargs: {"ok": True, "pid": 1, "workspaceId": "abc"},
    )
    seen = []
    monkeypatch.setattr(
        "frostguard_bridge.post_command",
        lambda workspace_id, port, chat_id, text, timeout=8.0: seen.append(text) or {"ok": True},
    )
    assert start_bot(_config("stable"))["transport"] == "telegram"
    assert stop_bot(_config("nightly"))["transport"] == "telegram"
    assert seen == ["/startbot", "/stopbot"]


def test_api_workspace_mismatch_does_not_send_telegram(monkeypatch):
    monkeypatch.setattr(
        "frostguard_bridge.api_request",
        lambda *args, **kwargs: {
            "ok": False,
            "statusCode": 409,
            "error": "workspace mismatch",
            "data": {"ok": False, "error": "workspace mismatch"},
            "transport": "api",
        },
    )
    monkeypatch.setattr(
        "frostguard_bridge.resolve_bridge_endpoint",
        lambda _config: {"identity": "abc", "port": 22728, "chatId": "99"},
    )
    monkeypatch.setattr(
        "frostguard_bridge.post_command",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("telegram")),
    )
    result = stop_bot(_config("nightly_dev"))
    assert result["ok"] is False
    assert "workspace mismatch" in result["message"]
    assert result["transport"] == "api"


def test_automation_trusts_api_bot_running(monkeypatch):
    monkeypatch.setattr("frostguard_bridge.automation_running", lambda _config: False)
    monkeypatch.setattr(
        "frostguard_logs.frostguard_task_queue_running",
        lambda _config: (_ for _ in ()).throw(AssertionError("log")),
    )
    assert FrostguardBackend().automation_active(_config("nightly_dev")) is False
