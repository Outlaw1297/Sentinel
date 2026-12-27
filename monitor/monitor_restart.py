"""Restart the Sentinel monitor stack from the API (phone / PWA)."""

from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

from paths import get_install_root, get_logs_dir, get_scripts_dir

logger = logging.getLogger("gnbots.restart")

_LAST_RESTART_AT = 0.0
_RESTART_COOLDOWN_SECONDS = 45.0


def _append_restart_log(message: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {message}\n"
    try:
        log_dir = get_logs_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        with (log_dir / "stack-start.log").open("a", encoding="utf-8") as handle:
            handle.write(line)
    except OSError:
        pass


def find_restart_script() -> Path | None:
    # The script resolves config, logs, and Sentinel.exe from its parent folder,
    # so the install copy must win over the PyInstaller _internal bundle.
    candidates = [
        get_install_root() / "scripts" / "restart-headless.ps1",
        get_scripts_dir() / "restart-headless.ps1",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


def _windows_restart_unavailable() -> dict[str, Any]:
    return {
        "ok": False,
        "started": False,
        "message": "Monitor restart is only supported on the Windows bot PC.",
    }


def _spawn_restart_script(script: Path, extra_args: list[str], log_label: str) -> dict[str, Any]:
    global _LAST_RESTART_AT
    install_root = get_install_root()
    creationflags = 0
    if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        creationflags |= subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined]
    # powershell.exe exits without running the script under DETACHED_PROCESS.
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        creationflags |= subprocess.CREATE_NO_WINDOW  # type: ignore[attr-defined]
    command = [
        "powershell.exe",
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-WindowStyle",
        "Hidden",
        "-File",
        str(script),
        *extra_args,
    ]
    try:
        proc = subprocess.Popen(
            command,
            cwd=str(install_root),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            creationflags=creationflags,
            close_fds=True,
            env=os.environ.copy(),
        )
    except OSError as exc:
        logger.warning("Failed to spawn restart script: %s", exc)
        _append_restart_log(f"{log_label} failed to spawn: {exc}")
        return {"ok": False, "started": False, "message": str(exc)}

    _LAST_RESTART_AT = time.time()
    _append_restart_log(f"{log_label} spawned pid={proc.pid} script={script} args={extra_args}")
    return {"ok": True, "started": True, "pid": proc.pid}


def restart_monitor_stack(*, force: bool = False) -> dict[str, Any]:
    """Spawn the Windows headless restart script and return immediately."""
    now = time.time()
    if not force and now - _LAST_RESTART_AT < _RESTART_COOLDOWN_SECONDS:
        remaining = int(_RESTART_COOLDOWN_SECONDS - (now - _LAST_RESTART_AT))
        return {
            "ok": False,
            "started": False,
            "message": f"Restart already requested recently. Wait {remaining}s and try again.",
        }

    if sys.platform != "win32":
        return _windows_restart_unavailable()

    script = find_restart_script()
    if script is None:
        return {
            "ok": False,
            "started": False,
            "message": "restart-headless.ps1 not found in the install scripts folder.",
        }

    spawned = _spawn_restart_script(script, [], "API restart")
    if not spawned.get("started"):
        return spawned
    return {
        **spawned,
        "message": (
            "Sentinel restart started. This dashboard will disconnect briefly — "
            "refresh in about 30 seconds."
        ),
    }


def shell_execute_runas(executable: str, parameters: str, directory: str) -> int:
    """Show the UAC prompt from this interactive session and start ``executable``."""
    return int(
        ctypes.windll.shell32.ShellExecuteW(
            None,
            "runas",
            executable,
            parameters or None,
            directory,
            1,
        )
    )


def _elevation_target() -> tuple[Path, str, Path] | None:
    root = get_install_root()
    release = root / "dist" / "GnBotsMonitor-Release" / "Sentinel.exe"
    if release.is_file():
        return release, "-Elevated", release.parent
    local = root / "Sentinel.exe"
    if local.is_file():
        return local, "-Elevated", root
    bat = root / "StartGnBotStack.bat"
    if bat.is_file():
        return bat, "", bat.parent
    return None


def elevate_monitor_stack(*, force: bool = False) -> dict[str, Any]:
    """Ask Windows to relaunch Sentinel as Administrator without stopping the bot."""
    global _LAST_RESTART_AT
    now = time.time()
    if not force and now - _LAST_RESTART_AT < _RESTART_COOLDOWN_SECONDS:
        remaining = int(_RESTART_COOLDOWN_SECONDS - (now - _LAST_RESTART_AT))
        return {
            "ok": False,
            "started": False,
            "message": f"Restart already requested recently. Wait {remaining}s and try again.",
        }

    if sys.platform != "win32":
        return _windows_restart_unavailable()

    try:
        from host_status import is_windows_admin

        if is_windows_admin():
            return {
                "ok": True,
                "started": False,
                "message": "Sentinel is already running as Administrator.",
            }
    except Exception:  # noqa: BLE001
        pass

    target = _elevation_target()
    if target is None:
        return {
            "ok": False,
            "started": False,
            "message": "Sentinel.exe was not found. Start it from the desktop shortcut once so the install path exists.",
        }

    executable, parameters, directory = target
    _append_restart_log(f"API elevate ShellExecute runas {executable}")
    try:
        code = shell_execute_runas(str(executable), parameters, str(directory))
    except OSError as exc:
        _append_restart_log(f"API elevate failed: {exc}")
        return {"ok": False, "started": False, "message": str(exc)}

    _LAST_RESTART_AT = time.time()
    if code <= 32:
        _append_restart_log(f"API elevate cancelled or failed code={code}")
        return {
            "ok": False,
            "started": False,
            "message": "Windows did not restart Sentinel. Approve the Administrator prompt and try again.",
        }
    _append_restart_log(f"API elevate started code={code}")
    return {
        "ok": True,
        "started": True,
        "message": (
            "Sentinel is restarting as Administrator. This page will disconnect briefly. "
            "Refresh in about 30 seconds. The bot keeps running."
        ),
    }


def reset_restart_cooldown_for_tests() -> None:
    global _LAST_RESTART_AT
    _LAST_RESTART_AT = 0.0
