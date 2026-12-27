"""Frostguard dashboard account slice shaped like GnBots dashboard accounts."""

from __future__ import annotations

from typing import Any


def build_frostguard_dashboard_slice(config: dict[str, Any]) -> dict[str, Any]:
    """Build accounts + botActive for Frostguard mode.

    Account rows mirror GnBots dashboard fields enough for the UI:
    id, name, instanceId/instanceIndex, inSession/isRunning from emulator
    running indexes, issues from workspace incidents.
    """
    from frostguard_workspace import (
        list_incidents,
        list_profiles,
        resolve_workspace,
        workspace_channel,
        workspace_status,
    )

    workspace = resolve_workspace(config)
    channel = workspace_channel(config, workspace)
    status = workspace_status(workspace, channel=channel)
    profiles = list_profiles(workspace)
    incidents = list_incidents(workspace)

    from collections import Counter

    from frostguard_logs import account_log_mtime, active_emulator_holders, frostguard_task_queue_running
    import frostguard_bridge as bridge

    queue_running = False
    process_up = False
    try:
        queue_running = frostguard_task_queue_running(config)
    except Exception:  # noqa: BLE001
        queue_running = False
    try:
        process_up = bridge.process_running(config)
    except Exception:  # noqa: BLE001
        process_up = False

    running: set[int] = set()
    try:
        from emulator_backend import get_emulator_backend

        running = set(get_emulator_backend(config).running_indexes(config) or set())
    except Exception:  # noqa: BLE001
        running = set()
    holders = active_emulator_holders(workspace / "logs" / "frostguard.log")
    indexes: list[int] = []
    log_mtime: dict[str, float] = {}
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        try:
            indexes.append(int(profile.get("instanceId", -1)))
        except (TypeError, ValueError):
            indexes.append(-1)
        profile_key = str(profile.get("id") or "").strip()
        if profile_key:
            log_mtime[profile_key] = account_log_mtime(workspace, profile_key)
    profiles_on_emulator = Counter(index for index in indexes if index >= 0)
    newest_on_emulator: dict[int, str] = {}
    for profile, index in zip(
        [row for row in profiles if isinstance(row, dict)],
        indexes,
    ):
        if index < 0:
            continue
        profile_key = str(profile.get("id") or "").strip()
        stamped = log_mtime.get(profile_key, 0.0)
        if stamped <= 0:
            continue
        current = newest_on_emulator.get(index)
        if current is None or stamped > log_mtime.get(current, 0.0):
            newest_on_emulator[index] = profile_key
        elif stamped == log_mtime.get(current, 0.0) and profile_key < current:
            newest_on_emulator[index] = profile_key

    incidents_by_profile: dict[str, list[dict[str, Any]]] = {}
    open_incidents: list[dict[str, Any]] = []
    for incident in incidents:
        if not isinstance(incident, dict):
            continue
        status_raw = str(incident.get("status") or "").strip().lower()
        if status_raw in {"closed", "resolved", "done", "dismissed"}:
            continue
        open_incidents.append(incident)
        pid = str(incident.get("profileId") or "").strip()
        if pid:
            incidents_by_profile.setdefault(pid, []).append(incident)

    accounts: list[dict[str, Any]] = []
    for profile in profiles:
        if not isinstance(profile, dict):
            continue
        instance_id = profile.get("instanceId", -1)
        try:
            index = int(instance_id)
        except (TypeError, ValueError):
            index = -1
        account_id = str(profile.get("id") or profile.get("name") or "").strip()
        profile_name = str(profile.get("name") or "").strip()
        holder = holders.get(index, "")
        shares_emulator = profiles_on_emulator.get(index, 0) > 1
        if shares_emulator:
            # One open emulator is one account. The slot line wins; otherwise the
            # newest account log on that emulator is the one still on screen.
            on_screen = holder.casefold() in {profile_name.casefold(), account_id.casefold()} if holder else False
            if holder:
                is_running = index in running and on_screen
            else:
                is_running = index in running and newest_on_emulator.get(index) == account_id
        else:
            is_running = index >= 0 and index in running
        issues = list(incidents_by_profile.get(account_id) or [])
        # Also attach unmatched open incidents once (shared) when profile has no id match —
        # keep per-account empty; global open list is returned separately.
        accounts.append(
            {
                "id": account_id,
                "name": str(profile.get("name") or account_id or "Profile"),
                "characterName": str(profile.get("characterName") or "").strip(),
                "playerId": str(profile.get("playerId") or "").strip(),
                "alliance": str(profile.get("alliance") or "").strip(),
                "state": str(profile.get("state") or "").strip(),
                "active": bool(profile.get("active", profile.get("enabled", True))),
                "enabled": bool(profile.get("enabled", profile.get("active", True))),
                "instanceId": index,
                "instanceIndex": index if index >= 0 else None,
                "emulatorNumber": profile.get("emulatorNumber"),
                "inSession": is_running,
                "isRunning": is_running,
                "isBooting": False,
                "isPaused": False,
                "restartAccount": False,
                "activeAction": "",
                "activeActionId": "",
                "nextTask": "",
                "nextTaskAt": None,
                "queueActive": False,
                "queuedCount": 0,
                "issues": issues,
                "source": "frostguard",
                "logStats": {
                    "errorsToday": 0,
                    "warningsToday": 0,
                    "runsToday": 0,
                    "uptimePercent": None,
                },
                "runtime": {"actionCount": 0, "latestAction": "", "latestAt": None},
            }
        )

    _attach_profile_tasks(config, workspace, accounts)
    _attach_profile_activity(workspace, accounts)

    accounts.sort(
        key=lambda row: (
            not row.get("active", False),
            not row.get("inSession", False),
            not row.get("isRunning", False),
            row.get("instanceId", 999) if row.get("instanceId", -1) >= 0 else 999,
            str(row.get("name") or "").lower(),
        )
    )

    if queue_running:
        bot_state = "Running"
    elif process_up:
        bot_state = "Open"
    else:
        bot_state = "Idle"
    max_sessions = _max_concurrent_instances(workspace)

    return {
        "accounts": accounts,
        "botActive": queue_running,
        "botState": bot_state,
        "workspace": status,
        "incidents": open_incidents[:50],
        "summary": {
            "totalAccounts": len(accounts),
            "activeProfileAccounts": sum(1 for row in accounts if row.get("active")),
            "activeSessions": sum(1 for row in accounts if row.get("inSession")),
            "running": sum(1 for row in accounts if row.get("isRunning")),
            "booting": 0,
            "maxSessions": max_sessions,
        },
    }


def _task_names(tasks: Any) -> list[str]:
    names: list[str] = []
    if not isinstance(tasks, list):
        return names
    for task in tasks:
        if isinstance(task, dict):
            name = str(task.get("taskName") or "").strip()
        else:
            name = str(task or "").strip()
        if name and name not in names:
            names.append(name)
    return names


def _profile_task_label(row: dict[str, Any]) -> str:
    current = str(row.get("currentTask") or "").strip()
    if current:
        return current
    if row.get("queueActive"):
        return "Waiting"
    if row.get("queueKnown"):
        return "Queue stopped"
    return ""


def _attach_profile_tasks(config: dict[str, Any], workspace: Any, accounts: list[dict[str, Any]]) -> None:
    """Fill the task each profile is running from Nightly Dev /api/v1/status."""
    import frostguard_bridge as bridge

    by_id: dict[str, dict[str, Any]] = {}
    if bridge.uses_native_api(config):
        try:
            probe = bridge.native_api_get(config, "/api/v1/status", timeout=4.0)
        except Exception:  # noqa: BLE001
            probe = {}
        data = probe.get("data") if isinstance(probe, dict) else None
        if isinstance(probe, dict) and probe.get("ok") and isinstance(data, dict):
            for account in data.get("accounts") or []:
                if not isinstance(account, dict) or account.get("id") is None:
                    continue
                next_task = account.get("nextTask") if isinstance(account.get("nextTask"), dict) else {}
                names = _task_names(account.get("executing"))
                by_id[str(account.get("id"))] = {
                    "currentTask": ", ".join(names),
                    "nextTask": str((next_task or {}).get("taskName") or "").strip(),
                    "nextTaskAt": (next_task or {}).get("nextExecutionTime"),
                    "queueActive": bool(account.get("queueActive")),
                    "queuedCount": int(account.get("queuedCount") or 0),
                    "queueKnown": True,
                }

    for row in accounts:
        info = by_id.get(str(row.get("id") or ""))
        if info is None and row.get("inSession"):
            fallback = _latest_logged_task(workspace, str(row.get("id") or ""))
            if fallback:
                info = {
                    "currentTask": fallback,
                    "nextTask": "",
                    "nextTaskAt": None,
                    "queueActive": True,
                    "queuedCount": 0,
                    "queueKnown": False,
                }
        if not info:
            continue
        row.update(info)
        label = _profile_task_label(row)
        row["activeAction"] = label
        runtime = row.get("runtime")
        if isinstance(runtime, dict):
            runtime["latestAction"] = label


def _attach_profile_activity(workspace: Any, accounts: list[dict[str, Any]]) -> None:
    from frostguard_activity import profile_activity

    try:
        activity = profile_activity(workspace, [str(row.get("id") or "") for row in accounts])
    except Exception:  # noqa: BLE001
        activity = {}
    for row in accounts:
        info = activity.get(str(row.get("id") or ""), {})
        stats = row["logStats"]
        for key in ("errorsToday", "warningsToday", "runsToday"):
            stats[key] = int(info.get(key) or 0)
        stats["source"] = info.get("countSource") or ""
        row["lastRunAt"] = info.get("lastRunAt")
        row["lastRunTask"] = info.get("lastRunTask") or ""
        if row.get("nextTaskAt"):
            row["nextRunAt"] = row["nextTaskAt"]
            row["nextRunTask"] = row.get("nextTask") or ""
            row["nextRunSource"] = "queue"
        elif row.get("active") and info.get("scheduledRunAt"):
            row["nextRunAt"] = info["scheduledRunAt"]
            row["nextRunTask"] = info.get("scheduledTask") or ""
            row["nextRunSource"] = "history"
        else:
            row["nextRunAt"] = None
            row["nextRunTask"] = ""
            row["nextRunSource"] = ""


def _latest_logged_task(workspace: Any, profile_id: str) -> str:
    """Last routine name in this profile's account log, used only when the API is absent."""
    from pathlib import Path
    import re

    from frostguard_logs import _tail_lines

    if not profile_id:
        return ""
    logs = Path(workspace) / "logs"
    if not logs.is_dir():
        return ""
    matches = list(logs.glob(f"account_*_{profile_id}.log"))
    if not matches:
        return ""
    path = max(matches, key=lambda item: item.stat().st_mtime)
    found = ""
    pattern = re.compile(r"\[INFO\]\s+([A-Za-z0-9]+Routine):")
    for line in _tail_lines(path, max_lines=80):
        match = pattern.search(line)
        if match:
            found = match.group(1)
            if found.endswith("Routine"):
                found = found[: -len("Routine")]
    return found


def _max_concurrent_instances(workspace: Any) -> int:
    """Frostguard Config → Instance Settings → Max Concurrent Instances."""
    from frostguard_workspace import read_global_config_value

    raw = read_global_config_value(workspace, "MAX_RUNNING_EMULATORS_INT")
    try:
        return max(0, int(str(raw).strip()))
    except (TypeError, ValueError):
        return 0
