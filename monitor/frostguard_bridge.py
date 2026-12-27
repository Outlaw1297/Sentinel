"""Sentinel-owned Frostguard control bridge (localhost /pid + /command).

Does not modify Frostguard/wosbot. Never logs watcher tokens.
"""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

from frostguard_workspace import (
    default_local_port,
    read_global_config_value,
    read_watcher_props,
    resolve_workspace,
    workspace_channel,
    workspace_identity,
    workspace_status,
)
from host_status import find_processes


def _hidden_kwargs() -> dict[str, Any]:
    try:
        from host_status import _hidden_windows_subprocess_kwargs

        return _hidden_windows_subprocess_kwargs()
    except Exception:  # noqa: BLE001
        return {}


def bridge_enabled(config: dict[str, Any]) -> bool:
    mode = str(config.get("frostguard_bridge_mode") or "localhost").strip().lower()
    return mode not in {"disabled", "off", "false", "0", "no"}


def resolve_bridge_endpoint(config: dict[str, Any]) -> dict[str, Any]:
    """Resolve workspace identity, port, and chat id for bridge calls."""
    workspace = resolve_workspace(config)
    channel = workspace_channel(config, workspace)
    status = workspace_status(workspace, channel=channel)
    props = read_watcher_props(workspace)
    identity = str(status.get("identity") or workspace_identity(channel, workspace))
    port = props.get("localPort")
    if port is None:
        override = config.get("frostguard_local_port")
        if override not in (None, ""):
            try:
                port = int(override)
            except (TypeError, ValueError):
                port = default_local_port(identity)
        else:
            port = int(status.get("localPort") or default_local_port(identity))
    chat_override = str(config.get("frostguard_chat_id") or "").strip()
    chat_id = chat_override or str(props.get("chatId") or "").strip()
    if not chat_id:
        chat_id = read_global_config_value(workspace, "TELEGRAM_ALLOWED_CHAT_ID_STRING")
    return {
        "workspace": workspace,
        "channel": channel,
        "identity": identity,
        "port": int(port),
        "chatId": chat_id,
        "watcherConfigured": bool(status.get("watcherConfigured")),
    }


def uses_native_api(config: dict[str, Any]) -> bool:
    """Nightly Dev exposes /api/v1 on its command port. Stable and Nightly do not."""
    return frostguard_channel_name(config) == "nightly_dev"


def api_request(
    method: str,
    workspace_id: str,
    port: int,
    path: str,
    *,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """Call the Nightly Dev local API. Auth is the workspace id header."""
    url = f"http://127.0.0.1:{int(port)}{path}"
    headers = {
        "X-Frostguard-Workspace": workspace_id,
        "Accept": "application/json",
    }
    try:
        response = httpx.request(method, url, headers=headers, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "transport": "api",
            "error": str(exc).strip() or exc.__class__.__name__,
            "port": int(port),
            "path": path,
        }
    data: dict[str, Any] | None = None
    try:
        parsed = response.json()
        if isinstance(parsed, dict):
            data = parsed
    except Exception:  # noqa: BLE001
        data = None
    ok = 200 <= response.status_code < 300 and (data is None or data.get("ok", True) is not False)
    error = None
    if not ok:
        error = str((data or {}).get("error") or (data or {}).get("message") or f"HTTP {response.status_code}")
    return {
        "ok": ok,
        "transport": "api",
        "statusCode": response.status_code,
        "data": data,
        "error": error,
        "port": int(port),
        "path": path,
    }


def native_api_get(config: dict[str, Any], path: str, *, timeout: float = 8.0) -> dict[str, Any]:
    """GET a Nightly Dev /api/v1 path using the selected workspace identity."""
    if not bridge_enabled(config):
        return {"ok": False, "error": "Frostguard bridge is disabled", "statusCode": None, "data": None}
    endpoint = resolve_bridge_endpoint(config)
    return api_request("GET", str(endpoint["identity"]), int(endpoint["port"]), path, timeout=timeout)


def native_api_ready(probe: dict[str, Any]) -> bool:
    """True when this build serves /api/v1. A 404 means the older Telegram-only server."""
    code = probe.get("statusCode")
    if code == 404:
        return False
    if code is None and probe.get("error"):
        return False
    return True


def fetch_pid(workspace_id: str, port: int, *, timeout: float = 2.0) -> dict[str, Any]:
    """GET http://127.0.0.1:{port}/pid → {pid, workspaceId, ...}."""
    url = f"http://127.0.0.1:{int(port)}/pid"
    try:
        response = httpx.get(url, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": str(exc).strip() or exc.__class__.__name__,
            "port": int(port),
        }
    if response.status_code != 200:
        return {
            "ok": False,
            "error": f"HTTP {response.status_code}",
            "port": int(port),
            "statusCode": response.status_code,
        }
    try:
        payload = response.json()
    except Exception:  # noqa: BLE001
        return {"ok": False, "error": "Invalid JSON from /pid", "port": int(port)}
    if not isinstance(payload, dict):
        return {"ok": False, "error": "Unexpected /pid payload", "port": int(port)}
    remote_id = str(payload.get("workspaceId") or payload.get("workspace_id") or "").strip()
    if workspace_id and remote_id and remote_id.lower() != str(workspace_id).lower():
        return {
            "ok": False,
            "error": "workspaceId mismatch",
            "port": int(port),
            "pid": payload.get("pid"),
            "workspaceId": remote_id,
        }
    return {
        "ok": True,
        "pid": payload.get("pid"),
        "workspaceId": remote_id or workspace_id,
        "port": int(port),
        "raw": payload,
    }


def post_command(
    workspace_id: str,
    port: int,
    chat_id: str,
    text: str,
    *,
    timeout: float = 8.0,
) -> dict[str, Any]:
    """POST /command with JSON type=message."""
    url = f"http://127.0.0.1:{int(port)}/command"
    body = {
        "type": "message",
        "chatId": chat_id,
        "text": text,
        "workspaceId": workspace_id,
    }
    try:
        response = httpx.post(url, json=body, timeout=timeout)
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "error": str(exc).strip() or exc.__class__.__name__,
            "port": int(port),
            "text": text,
        }
    ok = 200 <= response.status_code < 300
    result: dict[str, Any] = {
        "ok": ok,
        "statusCode": response.status_code,
        "port": int(port),
        "text": text,
    }
    try:
        result["data"] = response.json()
    except Exception:  # noqa: BLE001
        result["body"] = (response.text or "")[:500]
    if not ok and "error" not in result:
        result["error"] = f"HTTP {response.status_code}"
    return result


# Channel id → (install folder / process name, launcher file).
FROSTGUARD_APPS: dict[str, tuple[str, str]] = {
    "stable": ("Frostguard", "Frostguard.exe"),
    "nightly": ("Frostguard Nightly", "Frostguard Nightly.exe"),
    "nightly_dev": ("Frostguard Nightly Dev", "Frostguard Nightly Dev.exe"),
}


def frostguard_channel_name(config: dict[str, Any]) -> str:
    """Selected Frostguard application: stable, nightly, or nightly_dev."""
    raw = str(config.get("frostguard_channel") or "stable").strip().lower()
    return raw if raw in FROSTGUARD_APPS else "stable"


def frostguard_process_name(config: dict[str, Any]) -> str:
    """Image name of the selected application, without .exe.

    Stable is ``Frostguard``, Nightly is ``Frostguard Nightly``, and Nightly
    Dev is ``Frostguard Nightly Dev``. A saved name that is only one of those
    defaults follows the selected channel.
    """
    channel = frostguard_channel_name(config)
    default = FROSTGUARD_APPS[channel][0]
    known = {name.casefold() for name, _exe in FROSTGUARD_APPS.values()}
    raw = str(config.get("frostguard_process_name") or "").strip()
    if raw.lower().endswith(".exe"):
        raw = raw[:-4].strip()
    if not raw or raw.casefold() in known:
        return default
    return raw


def frostguard_install_channel(path: Path) -> str | None:
    """Which application an exe path belongs to, when the path says so."""
    folder = path.parent.name.casefold()
    stem = path.stem.casefold()
    # Longer install names first so "Frostguard Nightly Dev" is not read as Nightly.
    for channel in ("nightly_dev", "nightly", "stable"):
        install, exe = FROSTGUARD_APPS[channel]
        if folder == install.casefold() or stem == Path(exe).stem.casefold():
            return channel
    return None


def frostguard_exe_candidates(config: dict[str, Any]) -> list[Path]:
    """Launcher paths for the selected application only.

    Nightly does not fall back to stable ``Frostguard.exe``, and stable does
    not fall back to ``Frostguard Nightly.exe``.
    """
    candidates: list[Path] = []
    channel = frostguard_channel_name(config)
    install, exe_name = FROSTGUARD_APPS[channel]
    names = [exe_name]
    try:
        props = read_watcher_props(resolve_workspace(config))
    except Exception:  # noqa: BLE001
        props = {}
    jar = str(props.get("botJarPath") or "").strip()
    if jar:
        app_dir = Path(jar).expanduser()
        for name in names:
            candidates.append(app_dir.parent.parent / name)
            candidates.append(app_dir.parent / name)
    local = str(os.environ.get("LOCALAPPDATA") or "").strip()
    if local:
        candidates.append(Path(local) / install / names[0])
    return candidates


def resolve_frostguard_exe(config: dict[str, Any]) -> Path | None:
    """First existing launcher for the selected application, or None."""
    seen: set[str] = set()
    for path in frostguard_exe_candidates(config):
        try:
            resolved = path.expanduser()
        except OSError:
            continue
        key = str(resolved).lower()
        if key in seen:
            continue
        seen.add(key)
        if resolved.is_file():
            return resolved
    return None


def launch_frostguard_exe(config: dict[str, Any]) -> Path | None:
    """Exe to start for the selected application.

    An explicit ``frostguard_exe`` that points at the other install is ignored
    so Nightly cannot launch stable, and stable cannot launch Nightly.
    """
    channel = frostguard_channel_name(config)
    explicit = str(config.get("frostguard_exe") or "").strip()
    if explicit:
        path = Path(explicit).expanduser()
        detected = frostguard_install_channel(path)
        if detected is None or detected == channel:
            return path if path.is_file() else None
    return resolve_frostguard_exe(config)


def process_running(config: dict[str, Any]) -> bool:
    return bool(find_processes(frostguard_process_name(config)))


def process_pids(config: dict[str, Any]) -> list[int]:
    name = frostguard_process_name(config)
    pids: list[int] = []
    for proc in find_processes(name):
        try:
            pids.append(int(proc.pid))
        except (TypeError, ValueError, AttributeError):
            continue
    return pids


def host_start(config: dict[str, Any]) -> dict[str, Any]:
    if os.name != "nt":
        return {
            "ok": False,
            "action": "start",
            "message": "Frostguard host start is Windows-only on this Sentinel build.",
        }
    try:
        from host_status import clear_gnbots_user_stop_suppress

        clear_gnbots_user_stop_suppress()
    except Exception:  # noqa: BLE001
        pass
    label = frostguard_process_name(config)
    if process_running(config):
        return {
            "ok": True,
            "action": "start",
            "message": f"{label} already running.",
            "pids": process_pids(config),
        }
    path = launch_frostguard_exe(config)
    if path is None:
        install, exe_name = FROSTGUARD_APPS[frostguard_channel_name(config)]
        where = rf"%LOCALAPPDATA%\{install}\{exe_name}"
        return {
            "ok": False,
            "action": "start",
            "message": f"{label}.exe was not found at {where}",
        }
    try:
        subprocess.Popen(
            [str(path)],
            cwd=str(path.parent),
            **_hidden_kwargs(),
        )
    except OSError as exc:
        return {"ok": False, "action": "start", "message": str(exc)}
    time.sleep(1.0)
    running = process_running(config)
    return {
        "ok": running,
        "action": "start",
        "message": f"{label} start requested." if running else f"{label} start launched but process not seen yet.",
        "pids": process_pids(config),
    }


def host_stop(config: dict[str, Any]) -> dict[str, Any]:
    if os.name != "nt":
        return {
            "ok": False,
            "action": "stop",
            "message": "Frostguard host stop is Windows-only on this Sentinel build.",
        }
    name = frostguard_process_name(config)
    exe_name = name if name.lower().endswith(".exe") else f"{name}.exe"
    if process_running(config):
        try:
            from host_status import set_gnbots_user_stop_suppress

            set_gnbots_user_stop_suppress(120)
        except Exception:  # noqa: BLE001
            pass
    # Prefer pid from bridge when available.
    endpoint = resolve_bridge_endpoint(config)
    if bridge_enabled(config):
        pid_info = fetch_pid(endpoint["identity"], endpoint["port"])
        if pid_info.get("ok") and pid_info.get("pid"):
            try:
                pid = int(pid_info["pid"])
                subprocess.run(
                    ["taskkill.exe", "/F", "/PID", str(pid), "/T"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    **_hidden_kwargs(),
                )
            except (TypeError, ValueError, OSError, subprocess.SubprocessError):
                pass
    completed = subprocess.run(
        ["taskkill.exe", "/F", "/IM", exe_name, "/T"],
        capture_output=True,
        text=True,
        timeout=30,
        **_hidden_kwargs(),
    )
    time.sleep(1.0)
    still = process_running(config)
    message = (completed.stdout or completed.stderr or "").strip()
    return {
        "ok": not still,
        "action": "stop",
        "exitCode": completed.returncode,
        "message": message or ("Frostguard stopped." if not still else f"Could not stop {exe_name}."),
        "pids": process_pids(config),
    }


def host_restart(config: dict[str, Any]) -> dict[str, Any]:
    stop_result = host_stop(config)
    start_result = host_start(config)
    return {
        "ok": bool(start_result.get("ok")),
        "action": "restart",
        "stop": stop_result,
        "start": start_result,
        "message": start_result.get("message") or stop_result.get("message") or "restart",
    }


def host_action(config: dict[str, Any], action: str) -> dict[str, Any]:
    normalized = str(action or "").strip().lower()
    if normalized == "start":
        return host_start(config)
    if normalized == "stop":
        return host_stop(config)
    if normalized == "restart":
        return host_restart(config)
    return {"ok": False, "action": action, "message": f"Unknown host action: {action}"}


def _native_control(config: dict[str, Any], path: str, *, action: str) -> dict[str, Any] | None:
    """Start or stop through /api/v1 when this Nightly Dev build has it.

    Returns None so the caller can use the Telegram command server instead.
    """
    if not uses_native_api(config):
        return None
    endpoint = resolve_bridge_endpoint(config)
    probe = api_request("GET", endpoint["identity"], endpoint["port"], "/api/v1/status", timeout=2.0)
    if not native_api_ready(probe):
        return None
    if not probe.get("ok"):
        return {
            "ok": False,
            "transport": "api",
            "action": action,
            "message": f"Frostguard API unavailable: {probe.get('error') or 'offline'}",
            "pid": probe,
        }
    result = api_request("POST", endpoint["identity"], endpoint["port"], path)
    data = result.get("data") if isinstance(result.get("data"), dict) else {}
    message = str(data.get("message") or result.get("error") or action)
    return {
        "ok": bool(result.get("ok")),
        "transport": "api",
        "action": action,
        "message": message,
        "data": data,
        "statusCode": result.get("statusCode"),
    }


def start_bot(config: dict[str, Any]) -> dict[str, Any]:
    if not bridge_enabled(config):
        return {"ok": False, "message": "frostguard_bridge_mode is disabled."}
    native = _native_control(config, "/api/v1/bot/start", action="startbot")
    if native is not None:
        return native
    endpoint = resolve_bridge_endpoint(config)
    if not endpoint.get("chatId"):
        return {
            "ok": False,
            "message": "Frostguard watcher chatId not found (configure Telegram in Frostguard).",
        }
    pid_info = fetch_pid(endpoint["identity"], endpoint["port"])
    if not pid_info.get("ok"):
        return {
            "ok": False,
            "message": f"Frostguard /pid unavailable: {pid_info.get('error') or 'offline'}",
            "pid": pid_info,
        }
    result = post_command(
        endpoint["identity"],
        endpoint["port"],
        str(endpoint["chatId"]),
        "/startbot",
    )
    result["action"] = "startbot"
    result["transport"] = "telegram"
    return result


def stop_bot(config: dict[str, Any]) -> dict[str, Any]:
    if not bridge_enabled(config):
        return {"ok": False, "message": "frostguard_bridge_mode is disabled."}
    native = _native_control(config, "/api/v1/bot/stop", action="stopbot")
    if native is not None:
        return native
    endpoint = resolve_bridge_endpoint(config)
    if not endpoint.get("chatId"):
        return {
            "ok": False,
            "message": "Frostguard watcher chatId not found (configure Telegram in Frostguard).",
        }
    pid_info = fetch_pid(endpoint["identity"], endpoint["port"])
    if not pid_info.get("ok"):
        return {
            "ok": False,
            "message": f"Frostguard /pid unavailable: {pid_info.get('error') or 'offline'}",
            "pid": pid_info,
        }
    result = post_command(
        endpoint["identity"],
        endpoint["port"],
        str(endpoint["chatId"]),
        "/stopbot",
    )
    result["action"] = "stopbot"
    result["transport"] = "telegram"
    return result


def pid_online(config: dict[str, Any]) -> bool:
    if not bridge_enabled(config):
        return False
    endpoint = resolve_bridge_endpoint(config)
    if uses_native_api(config):
        probe = api_request("GET", endpoint["identity"], endpoint["port"], "/api/v1/status", timeout=2.0)
        if native_api_ready(probe):
            return bool(probe.get("ok"))
    info = fetch_pid(endpoint["identity"], endpoint["port"])
    return bool(info.get("ok"))


def automation_running(config: dict[str, Any]) -> bool | None:
    """Nightly Dev /api/v1/status botRunning. None when that API is not on this build."""
    if not bridge_enabled(config) or not uses_native_api(config):
        return None
    endpoint = resolve_bridge_endpoint(config)
    probe = api_request("GET", endpoint["identity"], endpoint["port"], "/api/v1/status", timeout=2.0)
    if not native_api_ready(probe) or not probe.get("ok"):
        return None
    data = probe.get("data") if isinstance(probe.get("data"), dict) else {}
    return bool(data.get("botRunning"))
