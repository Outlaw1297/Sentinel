"""Phone / PWA Sentinel monitor restart API."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import monitor_restart as restart
from app import app


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_cooldown():
    restart.reset_restart_cooldown_for_tests()
    yield
    restart.reset_restart_cooldown_for_tests()


def test_restart_rejected_on_non_windows(monkeypatch):
    monkeypatch.setattr(restart.sys, "platform", "linux")
    result = restart.restart_monitor_stack(force=True)
    assert result["ok"] is False
    assert result["started"] is False
    assert "Windows" in result["message"]


def test_restart_cooldown_blocks_second_call(monkeypatch):
    monkeypatch.setattr(restart.sys, "platform", "win32")
    script = Path("/tmp/restart-headless.ps1")
    monkeypatch.setattr(restart, "find_restart_script", lambda: script)
    monkeypatch.setattr(restart, "get_install_root", lambda: Path("/tmp"))
    fake = MagicMock()
    fake.pid = 99
    monkeypatch.setattr(restart.subprocess, "Popen", lambda *a, **k: fake)

    first = restart.restart_monitor_stack(force=True)
    assert first["ok"] is True
    assert first["started"] is True

    second = restart.restart_monitor_stack(force=False)
    assert second["ok"] is False
    assert "Wait" in second["message"]


def test_restart_api_returns_503_off_windows(client, monkeypatch):
    monkeypatch.setattr(restart.sys, "platform", "linux")
    with patch("push_notifications.push_enabled", return_value=False):
        response = client.post("/api/host/monitor/restart")
    assert response.status_code == 503
    assert "Windows" in response.json()["detail"]


def test_elevate_requests_uac_for_sentinel_exe(monkeypatch, tmp_path: Path):
    release = tmp_path / "dist" / "GnBotsMonitor-Release"
    release.mkdir(parents=True)
    exe = release / "Sentinel.exe"
    exe.write_text("", encoding="utf-8")
    monkeypatch.setattr(restart.sys, "platform", "win32")
    monkeypatch.setattr(restart, "get_install_root", lambda: tmp_path)
    monkeypatch.setattr("host_status.is_windows_admin", lambda: False)
    seen: dict[str, str] = {}

    def _runas(executable: str, parameters: str, directory: str) -> int:
        seen["executable"] = executable
        seen["parameters"] = parameters
        seen["directory"] = directory
        return 42

    monkeypatch.setattr(restart, "shell_execute_runas", _runas)

    result = restart.elevate_monitor_stack(force=True)

    assert result["ok"] is True
    assert result["started"] is True
    assert seen["executable"] == str(exe)
    assert seen["parameters"] == "-Elevated"
    assert "Administrator" in result["message"]


def test_elevate_skips_when_already_admin(monkeypatch):
    monkeypatch.setattr(restart.sys, "platform", "win32")
    monkeypatch.setattr("host_status.is_windows_admin", lambda: True)
    popen = MagicMock()
    monkeypatch.setattr(restart.subprocess, "Popen", popen)

    result = restart.elevate_monitor_stack(force=True)

    assert result["ok"] is True
    assert result["started"] is False
    assert "already" in result["message"].lower()
    popen.assert_not_called()


def test_restart_script_prefers_install_copy(monkeypatch, tmp_path: Path):
    install = tmp_path / "install"
    bundled = install / "_internal" / "scripts"
    for folder in (install / "scripts", bundled):
        folder.mkdir(parents=True)
        (folder / "restart-headless.ps1").write_text("# stub", encoding="utf-8")
    monkeypatch.setattr(restart, "get_install_root", lambda: install)
    monkeypatch.setattr(restart, "get_scripts_dir", lambda: bundled)

    assert restart.find_restart_script() == install / "scripts" / "restart-headless.ps1"


@pytest.mark.skipif(sys.platform != "win32", reason="Windows process flags only")
def test_restart_script_is_not_spawned_detached(monkeypatch, tmp_path: Path):
    monkeypatch.setattr(restart, "get_install_root", lambda: tmp_path)
    monkeypatch.setattr(restart, "_append_restart_log", lambda message: None)
    popen = MagicMock(return_value=MagicMock(pid=1))
    monkeypatch.setattr(restart.subprocess, "Popen", popen)

    restart._spawn_restart_script(tmp_path / "restart-headless.ps1", [], "test")

    flags = popen.call_args.kwargs["creationflags"]
    assert flags & restart.subprocess.CREATE_NO_WINDOW
    assert not flags & restart.subprocess.DETACHED_PROCESS


def test_restart_api_alias_and_success(client, tmp_path: Path, monkeypatch):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    script = scripts / "restart-headless.ps1"
    script.write_text("# stub", encoding="utf-8")
    fake = MagicMock()
    fake.pid = 4242

    with (
        patch("push_notifications.push_enabled", return_value=False),
        patch("monitor_restart.sys.platform", "win32"),
        patch("monitor_restart.find_restart_script", return_value=script),
        patch("monitor_restart.get_install_root", return_value=tmp_path),
        patch("monitor_restart.subprocess.Popen", return_value=fake) as popen,
    ):
        response = client.post("/api/host/sentinel/restart")

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["started"] is True
    assert body["pid"] == 4242
    assert popen.called
