"""Account Settings and Bulk Actions for a Frostguard workspace.

Frostguard stores per-profile task settings as flat ``config`` rows
(``profile_id`` + ``config_key`` + string ``value``), not GnBots action JSON.
Sentinel groups keys on Frostguard's per-account sidebar (City Upgrades,
City Events, Rally, Shop, Gather, Alliance, and the rest). Unknown keys stay
on a prefix group so older rows remain editable.

Writers touch user ``frostguard.db`` only, through ``open_db_readwrite``.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

from frostguard_workspace import (
    list_profiles,
    open_db_readonly,
    open_db_readwrite,
    resolve_workspace,
    set_profile_enabled,
)

PROFILE_NAME = "Frostguard"
PROGRAM = "frostguard"

_TYPE_SUFFIXES = ("_BOOL", "_INT", "_LONG", "_STRING", "_DOUBLE", "_FLOAT", "_JSON")
_PRIMARY_SUFFIXES = ("_BOOL", "_ENABLED_BOOL", "_TASK_BOOL", "_EVENT_BOOL")
_KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_GROUP_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
_INT_RE = re.compile(r"-?\d+")
_VALUE_LIMIT = 255


class FrostguardSettingsError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def workspace_for(config: dict[str, Any]) -> Path:
    return resolve_workspace(config)


def list_accounts(workspace: Path) -> list[dict[str, Any]]:
    accounts = list_identities(workspace)
    for row in accounts:
        row["program"] = PROGRAM
    return accounts


def list_account_actions(workspace: Path, account_id: str, channel: str | None = None) -> dict[str, Any]:
    from frostguard_account_pages import account_pages, channel_name

    account = _require_account(workspace, account_id)
    grouped = _grouped_config(workspace, channel).get(account["id"], {})
    actions = []
    for page in account_pages(channel):
        values = _with_layout_defaults(page["id"], _page_values(grouped, page["id"]), channel)
        actions.append(_action_payload(page["id"], values, include_primary=False, channel=channel))
    profile = read_profile(workspace, account["id"], channel)
    return {
        "id": account["id"],
        "name": account["name"],
        "instanceId": account["instanceId"],
        "active": account["active"],
        "program": PROGRAM,
        "channel": channel_name(channel),
        "advanced": None,
        "profile": profile,
        "tags": list_tags(workspace),
        "pages": account_pages(channel),
        "bulkPages": account_pages(channel, bulk=True),
        "actions": actions,
    }


def update_account_action(
    workspace: Path,
    account_id: str,
    action_id: str,
    *,
    is_active: bool | None = None,
    fields: dict[str, Any] | None = None,
    schedule_rules: list[Any] | None = None,
    reset_schedule_timers: bool | None = None,
) -> dict[str, Any]:
    if schedule_rules is not None or reset_schedule_timers:
        raise FrostguardSettingsError(
            "Frostguard task groups do not use GnBots schedule rules. "
            "Those rules apply only while GnBots is the active program."
        )
    account = _require_account(workspace, account_id)
    group = _require_group(action_id)
    grouped = _grouped_config(workspace)
    current = _with_layout_defaults(group, _page_values(grouped.get(account["id"], {}), group), None)
    if not current and not fields and is_active is None:
        raise FrostguardSettingsError(f"Frostguard task group not found: {action_id}", status=404)

    pending: dict[str, Any] = {}
    for key, raw in (fields or {}).items():
        clean = str(key or "").strip()
        if not _key_belongs_to_page(clean, group):
            raise FrostguardSettingsError(f"{clean} is not part of {group}.")
        pending[clean] = raw
    pending = _expand_virtual_fields(group, pending, current)
    primary = _primary_key(group, list(current.keys()) + list(pending.keys()))
    if is_active is not None and not primary:
        from frostguard_account_pages import account_page_toggle

        primary = account_page_toggle(group) or None
    if is_active is not None and primary:
        pending[primary] = bool(is_active)
    if not pending:
        raise FrostguardSettingsError("No Frostguard task settings were provided.")

    _write_values(workspace, account["id"], pending)
    refreshed = _with_layout_defaults(
        group,
        _page_values(_grouped_config(workspace).get(account["id"], {}), group),
        None,
    )
    return _action_payload(group, refreshed, include_primary=False)


def list_field_catalog(workspace: Path, channel: str | None = None) -> list[dict[str, Any]]:
    catalog: dict[str, dict[str, dict[str, Any]]] = {}
    titles: dict[str, str] = {}
    for _account_id, groups in _grouped_config(workspace, channel).items():
        for group, values in groups.items():
            titles.setdefault(group, _group_title(group))
            fields = catalog.setdefault(group, {})
            for key, raw in values.items():
                fields[key] = _field_payload(key, raw)
    rows: list[dict[str, Any]] = []
    for group in sorted(catalog, key=lambda item: titles.get(item, item).lower()):
        fields = list(catalog[group].values())
        fields.sort(key=lambda item: str(item.get("label") or item.get("key") or "").lower())
        rows.append(
            {
                "scriptId": f"frostguard.{group}",
                "scriptSuffix": group,
                "title": titles.get(group) or _group_title(group),
                "fields": fields,
            }
        )
    return rows


def read_field_rows(workspace: Path, script_suffix: str, field_key: str) -> dict[str, Any]:
    group = _require_group(script_suffix)
    key = str(field_key or "").strip()
    if not key:
        return {"field": None, "accounts": []}
    if _group_of(key) != group:
        raise FrostguardSettingsError(f"{key} is not part of {group}.")

    accounts = {row["id"]: row for row in list_accounts(workspace)}
    field_meta: dict[str, Any] | None = None
    rows: list[dict[str, Any]] = []
    for account_id, groups in _grouped_config(workspace).items():
        values = groups.get(group) or {}
        if key not in values:
            continue
        account = accounts.get(account_id)
        if account is None:
            continue
        field = _field_payload(key, values[key])
        field_meta = field
        rows.append(
            {
                "accountId": account_id,
                "accountName": account["name"],
                "instanceId": account["instanceId"],
                "active": account["active"],
                "actionId": group,
                "value": field["value"],
                "display": field["display"],
            }
        )
    rows.sort(
        key=lambda item: (
            int(item["instanceId"]) if isinstance(item.get("instanceId"), int) else 9999,
            str(item.get("accountName") or "").lower(),
        )
    )
    return {"field": field_meta, "accounts": rows}


def bulk_update_field(
    workspace: Path,
    script_suffix: str,
    field_key: str,
    updates: list[dict[str, Any]],
) -> dict[str, Any]:
    group = _require_group(script_suffix)
    key = str(field_key or "").strip()
    if _group_of(key) != group:
        raise FrostguardSettingsError(f"{key} is not part of {group}.")
    known = _known_keys(workspace)
    if key not in known:
        raise FrostguardSettingsError(f"Unknown Frostguard setting: {key}", status=404)
    if not updates:
        raise FrostguardSettingsError("No Frostguard task settings were provided.")

    accounts = {row["id"]: row for row in list_accounts(workspace)}
    pending_by_account: dict[str, Any] = {}
    for item in updates:
        account_id = str((item or {}).get("accountId") or "").strip()
        if account_id not in accounts:
            raise FrostguardSettingsError(f"Account not found in Frostguard: {account_id}", status=404)
        pending_by_account[account_id] = item.get("value")

    _write_account_values(workspace, {account_id: {key: value} for account_id, value in pending_by_account.items()})
    payload = read_field_rows(workspace, group, key)
    payload["updated"] = len(pending_by_account)
    return payload


def set_account_enabled(workspace: Path, account_id: str, active: bool) -> dict[str, Any]:
    account = _require_account(workspace, account_id)
    result = set_profile_enabled(workspace, account["id"], bool(active))
    if not result.get("ok"):
        message = str(result.get("message") or "Could not update the Frostguard account.")
        status = 404 if "not found" in message.lower() else 400
        raise FrostguardSettingsError(message, status=status)
    refreshed = _require_account(workspace, account["id"])
    refreshed["active"] = bool(active)
    return refreshed


_SECRET_MARKERS = ("TOKEN", "PASSWORD", "SECRET", "CHAT_ID")
_IDENTITY_LIMITS = {
    "name": 255,
    "characterName": 255,
    "playerId": 255,
    "alliance": 3,
    "state": 255,
}


def list_identities(workspace: Path) -> list[dict[str, Any]]:
    """Frostguard accounts are rows, not GnBots profiles.

    Each row keeps the account name plus the in-game player id, alliance code,
    and state (server) number.
    """
    rows = _load_identity_rows(workspace)
    rows.sort(
        key=lambda item: (
            int(item["instanceId"]) if isinstance(item.get("instanceId"), int) else 9999,
            str(item.get("name") or "").lower(),
        )
    )
    return [row for row in rows if row.get("id")]


_PROFILE_HOURS_RE = re.compile(r"^$|^\d{2}:\d{2}-\d{2}:\d{2}$")
_PROTECTION_OFF = "Off"
_PROTECTION_BLOCK = "Block rally-starting tasks (Recommended)"
_PROTECTION_PAUSE = "Pause all scheduled tasks"
_TRIGGER_TIMER = "Timer only (Recommended)"
_TRIGGER_ICON = "Timer + icon fallback"
_VIRTUAL_BEAR_KEYS = {
    "BEAR_TRAP_TIMER_1_PROTECTION_STRING",
    "BEAR_TRAP_TIMER_2_PROTECTION_STRING",
    "BEAR_TRAP_PARTICIPATION_TRIGGER_STRING",
}
_HIDDEN_BEAR_KEYS = {
    "BEAR_TRAP_TIMER_1_ENABLED_BOOL",
    "BEAR_TRAP_TIMER_2_ENABLED_BOOL",
    "BEAR_TRAP_TIMER_1_BLOCK_RALLIES_BOOL",
    "BEAR_TRAP_TIMER_2_BLOCK_RALLIES_BOOL",
    "BEAR_TRAP_TIMER_1_PAUSE_ALL_TASKS_BOOL",
    "BEAR_TRAP_TIMER_2_PAUSE_ALL_TASKS_BOOL",
    "BEAR_TRAP_ICON_PARTICIPATION_FALLBACK_BOOL",
}


def list_tags(workspace: Path) -> list[dict[str, Any]]:
    try:
        conn = open_db_readonly(workspace)
    except (FileNotFoundError, sqlite3.Error, OSError):
        return []
    try:
        tables = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "profile_tags" not in tables:
            return []
        rows = conn.execute("SELECT id, name, color FROM profile_tags ORDER BY name COLLATE NOCASE").fetchall()
    except sqlite3.Error:
        return []
    finally:
        conn.close()
    return [
        {"id": str(row[0]), "name": str(row[1] or "").strip(), "color": str(row[2] or "#388bfd")}
        for row in rows
        if str(row[1] or "").strip()
    ]


def read_profile(workspace: Path, account_id: str, channel: str | None = None) -> dict[str, Any]:
    from frostguard_account_pages import channel_name

    account = _require_account(workspace, account_id)
    hours = _profile_hours(workspace, account["id"])
    hours_available = channel_name(channel) == "nightly_dev" if channel is not None else bool(hours.get("available"))
    return {
        **account,
        "emulator": "" if account.get("instanceId") in (None, -1) else str(account.get("instanceId")),
        "reconnectMinutes": account.get("reconnectMinutes", 0),
        "priority": account.get("priority", 50),
        "enabled": bool(account.get("active", True)),
        "activeHoursWeekday": hours.get("weekday", ""),
        "activeHoursWeekend": hours.get("weekend", ""),
        "activeHoursAvailable": hours_available,
        "tags": account.get("tags") or [],
    }


def update_profile(workspace: Path, account_id: str, changes: dict[str, Any]) -> dict[str, Any]:
    account = _require_account(workspace, account_id)
    if not changes:
        raise FrostguardSettingsError("No Frostguard profile settings were provided.")

    identity: dict[str, Any] = {"accountId": account["id"]}
    for key in ("name", "characterName", "playerId", "alliance", "state"):
        if key in changes and changes.get(key) is not None:
            identity[key] = changes.get(key)
    if len(identity) > 1:
        update_identities(workspace, [identity])

    profile_fields: dict[str, Any] = {}
    if "emulator" in changes and changes.get("emulator") is not None:
        text = str(changes.get("emulator")).strip()
        if not text or not _INT_RE.fullmatch(text):
            raise FrostguardSettingsError("Emulator must be a whole number.")
        profile_fields["emulator_number"] = text
    if "reconnectMinutes" in changes and changes.get("reconnectMinutes") is not None:
        text = str(changes.get("reconnectMinutes")).strip()
        if not _INT_RE.fullmatch(text) or int(text) < 0:
            raise FrostguardSettingsError("Reconnect must be a whole number of minutes.")
        profile_fields["reconnection_time"] = int(text)
    if "priority" in changes and changes.get("priority") is not None:
        text = str(changes.get("priority")).strip()
        if not _INT_RE.fullmatch(text) or not 0 <= int(text) <= 100:
            raise FrostguardSettingsError("Priority must be a whole number from 0 to 100.")
        profile_fields["priority"] = int(text)
    if "enabled" in changes and changes.get("enabled") is not None:
        set_account_enabled(workspace, account["id"], bool(changes.get("enabled")))
    if profile_fields:
        _write_profile_columns(workspace, account["id"], profile_fields)

    hours: dict[str, str] = {}
    if "activeHoursWeekday" in changes and changes.get("activeHoursWeekday") is not None:
        hours["ACTIVE_HOURS_WEEKDAY_STRING"] = _clean_hours(changes.get("activeHoursWeekday"))
    if "activeHoursWeekend" in changes and changes.get("activeHoursWeekend") is not None:
        hours["ACTIVE_HOURS_WEEKEND_STRING"] = _clean_hours(changes.get("activeHoursWeekend"))
    if hours:
        _write_profile_config(workspace, account["id"], hours)

    if "tags" in changes and changes.get("tags") is not None:
        _write_profile_tags(workspace, account["id"], changes.get("tags"))
    if "newTag" in changes and str(changes.get("newTag") or "").strip():
        _add_profile_tag(workspace, account["id"], str(changes.get("newTag")).strip())

    return read_profile(workspace, account["id"])


def read_setup(workspace: Path, account_id: str, setup: str, channel: str | None = None) -> dict[str, Any]:
    detail = list_account_actions(workspace, account_id, channel)
    group = _require_group(setup)
    action = next((item for item in detail["actions"] if item["id"] == group), None)
    if action is None:
        raise FrostguardSettingsError(f"Frostguard task group not found: {setup}", status=404)
    return action


def bulk_apply_setup(
    workspace: Path,
    setup: str,
    account_ids: list[str],
    *,
    is_active: bool | None = None,
    fields: dict[str, Any] | None = None,
    channel: str | None = None,
) -> dict[str, Any]:
    group = _require_group(setup)
    ids = [str(item or "").strip() for item in account_ids if str(item or "").strip()]
    if not ids:
        raise FrostguardSettingsError("Choose at least one profile.")
    if is_active is None and not fields:
        raise FrostguardSettingsError("No Frostguard task settings were provided.")
    updated = []
    for account_id in ids:
        updated.append(
            update_account_action(
                workspace,
                account_id,
                group,
                is_active=is_active,
                fields=fields,
            )
        )
    return {"updated": len(updated), "setup": group, "accountIds": ids, "channel": channel or ""}


def update_identities(workspace: Path, updates: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not updates:
        raise FrostguardSettingsError("No Frostguard account updates were provided.")
    current = {row["id"]: row for row in list_identities(workspace)}
    pending: dict[str, dict[str, str]] = {}
    for item in updates:
        account_id = str((item or {}).get("accountId") or "").strip()
        if account_id not in current:
            raise FrostguardSettingsError(f"Account not found in Frostguard: {account_id}", status=404)
        fields: dict[str, str] = {}
        for key in ("name", "characterName", "playerId", "alliance", "state"):
            if key not in item or item.get(key) is None:
                continue
            fields[key] = _clean_identity_value(key, item.get(key))
        if "name" in fields and not fields["name"]:
            raise FrostguardSettingsError("Account name is required.")
        if fields:
            pending[account_id] = fields
    if not pending:
        raise FrostguardSettingsError("No Frostguard account updates were provided.")
    _write_identity_fields(workspace, pending)
    return list_identities(workspace)


def list_global_settings(workspace: Path) -> dict[str, Any]:
    """Frostguard Config window: emulator, instance, game, and analytics.

    Alliance, city, gather, and the other workbench pages are per account.
    """
    from frostguard_settings_pages import bot_setting_groups

    raw_rows = _global_config_rows(workspace)
    settings: dict[str, Any] = {}
    present = {str(key).upper(): (key, raw) for key, raw in raw_rows.items()}
    groups: list[dict[str, Any]] = []
    for spec in bot_setting_groups():
        fields: list[dict[str, Any]] = []
        for item in spec["fields"]:
            found = present.get(str(item["key"]).upper())
            if not found:
                continue
            key, raw = found
            if _is_secret_key(key):
                continue
            settings[key] = _parse_stored(key, raw)
            field = _field_payload(key, raw)
            field["label"] = item["label"]
            fields.append(
                {
                    "key": field["key"],
                    "label": field["label"],
                    "type": field["type"],
                }
            )
        if not fields:
            continue
        groups.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "description": spec["description"],
                "fields": fields,
            }
        )
    return {"settings": settings, "groups": groups}


def update_global_setting(workspace: Path, key: str, raw: Any) -> Any:
    clean = str(key or "").strip()
    if not clean or not _KEY_RE.match(clean):
        raise FrostguardSettingsError(f"Unsupported Frostguard setting: {key}")
    if _is_secret_key(clean):
        raise FrostguardSettingsError("That Frostguard setting is not editable here.", status=403)
    current = _global_config_rows(workspace)
    if clean not in current:
        raise FrostguardSettingsError(f"Unknown Frostguard setting: {clean}", status=404)
    stored = _store_value(clean, raw, sample=current.get(clean))
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        updated = conn.execute(
            """
            UPDATE config
            SET value = ?
            WHERE profile_id IS NULL
              AND config_key = ?
            """,
            (stored, clean),
        )
        if not updated.rowcount:
            raise FrostguardSettingsError(f"Unknown Frostguard setting: {clean}", status=404)
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()
    return _parse_stored(clean, stored)


def reject_gnbots_only(feature: str) -> None:
    raise FrostguardSettingsError(
        f"{feature} applies only while GnBots is the active program. "
        "Frostguard accounts use the task settings for the active program."
    )


def _is_secret_key(key: str) -> bool:
    upper = str(key or "").upper()
    return any(marker in upper for marker in _SECRET_MARKERS)


def _clean_identity_value(key: str, raw: Any) -> str:
    text = "" if raw is None else str(raw).strip()
    if key == "alliance":
        text = text.upper()
    limit = _IDENTITY_LIMITS[key]
    if len(text) > limit:
        label = {
            "name": "Account name",
            "characterName": "Character name",
            "playerId": "Player id",
            "alliance": "Alliance",
            "state": "State",
        }[key]
        raise FrostguardSettingsError(f"{label} must be {limit} characters or fewer.")
    return text


def _load_identity_rows(workspace: Path) -> list[dict[str, Any]]:
    try:
        conn = open_db_readonly(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "profiles" not in tables:
            profiles = list_profiles(workspace)
            return [
                {
                    "id": str(profile.get("id") or ""),
                    "name": str(profile.get("name") or profile.get("id") or "Account"),
                    "characterName": "",
                    "playerId": "",
                    "alliance": "",
                    "state": "",
                    "instanceId": profile.get("instanceId", -1),
                    "active": bool(profile.get("active", True)),
                    "reconnectMinutes": 0,
                    "priority": 50,
                    "tags": [],
                }
            for profile in profiles
        ]
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(profiles)")}
        wanted = [
            "id",
            "enabled",
            "profile_name",
            "character_name",
            "character_id",
            "character_alliance_code",
            "character_server",
            "emulator_number",
            "reconnection_time",
            "priority",
        ]
        selected = [name for name in wanted if name in columns]
        if "id" not in selected or "profile_name" not in selected:
            return []
        quoted = ", ".join(f'"{name}"' for name in selected)
        fetched = conn.execute(f"SELECT {quoted} FROM profiles").fetchall()
        tag_map = _tag_assignments(conn, tables)
    except sqlite3.Error as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()

    rows: list[dict[str, Any]] = []
    for record in fetched:
        mapping = {selected[index]: record[index] for index in range(len(selected))}
        instance_id = -1
        if mapping.get("emulator_number") is not None:
            try:
                instance_id = int(str(mapping.get("emulator_number")).strip())
            except (TypeError, ValueError):
                instance_id = -1
        enabled = mapping.get("enabled")
        active = True if enabled is None else str(enabled).strip().lower() not in {"0", "false", "no", "off"}
        name = str(mapping.get("profile_name") or "").strip() or str(mapping.get("id") or "Account")
        reconnect = 0
        if mapping.get("reconnection_time") is not None:
            try:
                reconnect = int(mapping.get("reconnection_time"))
            except (TypeError, ValueError):
                reconnect = 0
        priority = 50
        if mapping.get("priority") is not None:
            try:
                priority = int(mapping.get("priority"))
            except (TypeError, ValueError):
                priority = 50
        account_id = str(mapping.get("id") or "").strip()
        rows.append(
            {
                "id": account_id,
                "name": name,
                "characterName": str(mapping.get("character_name") or "").strip(),
                "playerId": str(mapping.get("character_id") or "").strip(),
                "alliance": str(mapping.get("character_alliance_code") or "").strip(),
                "state": str(mapping.get("character_server") or "").strip(),
                "instanceId": instance_id,
                "active": active,
                "reconnectMinutes": reconnect,
                "priority": priority,
                "tags": tag_map.get(account_id, []),
            }
        )
    return rows


def _write_identity_fields(workspace: Path, pending: dict[str, dict[str, str]]) -> None:
    column_for = {
        "name": "profile_name",
        "characterName": "character_name",
        "playerId": "character_id",
        "alliance": "character_alliance_code",
        "state": "character_server",
    }
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(profiles)")}
        for account_id, fields in pending.items():
            assignments: list[str] = []
            values: list[Any] = []
            for key, column in column_for.items():
                if key not in fields or column not in columns:
                    continue
                assignments.append(f'"{column}" = ?')
                values.append(fields[key])
            if not assignments:
                continue
            profile_key: int | str = int(account_id) if account_id.isdigit() else account_id
            values.append(profile_key)
            updated = conn.execute(
                f'UPDATE profiles SET {", ".join(assignments)} WHERE id = ?',
                values,
            )
            if not updated.rowcount:
                raise FrostguardSettingsError(f"Account not found in Frostguard: {account_id}", status=404)
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()


def _global_config_rows(workspace: Path) -> dict[str, str]:
    try:
        conn = open_db_readonly(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "config" not in tables:
            return {}
        fetched = conn.execute(
            """
            SELECT config_key, value
            FROM config
            WHERE profile_id IS NULL
              AND config_key IS NOT NULL
            """
        ).fetchall()
    except sqlite3.Error as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()
    rows: dict[str, str] = {}
    for config_key, value in fetched:
        key = str(config_key or "").strip()
        if key:
            rows[key] = "" if value is None else str(value)
    return rows


def _require_account(workspace: Path, account_id: str) -> dict[str, Any]:
    want = str(account_id or "").strip()
    for account in list_accounts(workspace):
        if account["id"] == want:
            return account
    raise FrostguardSettingsError(f"Account not found in Frostguard: {want}", status=404)


def _require_group(action_id: str) -> str:
    group = str(action_id or "").strip().lower()
    if not group or not _GROUP_RE.match(group):
        raise FrostguardSettingsError("Frostguard task group is required.", status=400)
    return group


def _is_workbench_group(group: str) -> bool:
    from frostguard_settings_pages import is_workbench_page

    return bool(group) and is_workbench_page(group)


def _is_bot_setting(key: str) -> bool:
    from frostguard_settings_pages import is_bot_setting

    return is_bot_setting(key)


def _is_hidden_setting(key: str) -> bool:
    from frostguard_settings_pages import is_hidden_key

    return is_hidden_key(key)


def _group_of(config_key: str) -> str:
    from frostguard_account_pages import account_page_for_key
    from frostguard_settings_pages import group_for_key

    page = account_page_for_key(config_key)
    if page:
        return page
    known = group_for_key(config_key)
    if known is not None:
        return known
    text = str(config_key or "").strip()
    if "_" not in text:
        return text.lower()
    return text.split("_", 1)[0].lower()


def _group_title(group: str) -> str:
    from frostguard_account_pages import account_page_title
    from frostguard_settings_pages import page_title

    titled = account_page_title(group) or page_title(group)
    if titled:
        return titled
    return group.replace("_", " ").strip().title() or group


def _group_description(group: str) -> str:
    from frostguard_account_pages import account_page_description
    from frostguard_settings_pages import page_description

    return account_page_description(group) or page_description(group)


def _group_sort_key(group: str, title: str) -> tuple[int, int | str]:
    from frostguard_account_pages import account_page_sort
    from frostguard_settings_pages import page_sort_key

    order = account_page_sort(group)
    if order[0] == 0:
        return order
    return page_sort_key(group, title)


def _field_label(key: str) -> str:
    stem = str(key or "")
    upper = stem.upper()
    for suffix in _TYPE_SUFFIXES:
        if upper.endswith(suffix):
            stem = stem[: -len(suffix)]
            upper = stem.upper()
            break
    for prefix in ("BOOL_", "INT_", "LONG_", "STRING_"):
        if upper.startswith(prefix):
            stem = stem[len(prefix) :]
            break
    label = stem.replace("_", " ").strip().title()
    return label or key


def _is_bool_key(key: str) -> bool:
    upper = str(key or "").upper()
    return upper.endswith("_BOOL") or upper.startswith("BOOL_")


def _infer_type(key: str, raw: Any) -> str:
    upper = str(key or "").upper()
    if _is_bool_key(key):
        return "boolean"
    if upper.endswith("_INT") or upper.endswith("_LONG") or upper.startswith("INT_"):
        if _INT_RE.fullmatch(str(raw or "").strip()):
            return "number"
    return "text"


def _parse_stored(key: str, raw: Any) -> Any:
    text = "" if raw is None else str(raw)
    kind = _infer_type(key, text)
    if kind == "boolean":
        return text.strip().lower() in {"1", "true", "yes", "on"}
    if kind == "number":
        stripped = text.strip()
        return int(stripped) if _INT_RE.fullmatch(stripped) else 0
    return text


def _display(key: str, raw: Any) -> str:
    kind = _infer_type(key, raw)
    if kind == "boolean":
        return "On" if _parse_stored(key, raw) else "Off"
    if raw is None or str(raw) == "":
        return "—"
    return str(raw)


def _field_payload(key: str, raw: Any, *, section: str = "") -> dict[str, Any]:
    from frostguard_account_pages import account_field_meta, account_option_label

    meta = account_field_meta(key) or {}
    options = list(meta.get("options") or [])
    value = raw if str(key).upper() in _VIRTUAL_BEAR_KEYS else _parse_stored(key, raw)
    if str(key).upper() in _VIRTUAL_BEAR_KEYS:
        value = "" if raw is None else str(raw)
    if options:
        current = "" if value is None else str(value)
        if current and current not in options:
            options.insert(0, current)
    return {
        "key": key,
        "label": meta.get("label") or _field_label(key),
        "type": "select" if options else _infer_type(key, raw),
        "value": value,
        "display": _display(key, raw) if str(key).upper() not in _VIRTUAL_BEAR_KEYS else str(value or "—"),
        "options": options,
        "optionLabels": {option: account_option_label(option) for option in options},
        "section": section or meta.get("section") or "",
        "beside": meta.get("beside") or "",
    }


def _primary_key(group: str, keys: list[str]) -> str | None:
    from frostguard_account_pages import account_page_toggle, account_sections

    by_upper = {str(key).upper(): str(key) for key in keys}
    explicit = account_page_toggle(group)
    if explicit:
        return by_upper.get(explicit) or explicit
    if account_sections(group):
        return None
    prefix = group.upper().replace("-", "_")
    plain = f"{prefix}_BOOL"
    if plain in by_upper:
        return by_upper[plain]
    for suffix in _PRIMARY_SUFFIXES:
        candidate = f"{prefix}{suffix}"
        if candidate in by_upper:
            return by_upper[candidate]
    return None


def _ordered_field_keys(group: str, values: dict[str, str], primary: str | None, *, include_primary: bool) -> list[str]:
    from frostguard_account_pages import account_sections

    present = {str(key).upper(): key for key in values}
    ordered: list[str] = []
    layout = account_sections(group)
    for _section, fields in layout:
        for key, _label, _beside in fields:
            actual = present.get(key) or key
            if actual in ordered or key in {str(item).upper() for item in ordered}:
                continue
            if not include_primary and primary and str(actual).upper() == str(primary).upper():
                continue
            ordered.append(actual)
    if layout:
        return ordered
    leftovers = [
        key
        for key in values
        if key not in ordered and (include_primary or not primary or key != primary)
    ]
    leftovers.sort(key=lambda item: _field_label(item).lower())
    return ordered + leftovers


def _action_payload(
    group: str,
    values: dict[str, str],
    *,
    include_primary: bool,
    channel: str | None = None,
) -> dict[str, Any]:
    from frostguard_account_pages import account_cards, account_field_meta, account_header_title, account_sections, key_allowed

    values = _with_virtual_fields(group, dict(values))
    primary = _primary_key(group, list(values.keys()))
    has_layout = bool(account_sections(group))

    fields = []
    for key in _ordered_field_keys(group, values, primary, include_primary=include_primary):
        if str(key).upper() in _HIDDEN_BEAR_KEYS:
            continue
        if channel is not None and not key_allowed(key, channel) and str(key).upper() not in _VIRTUAL_BEAR_KEYS:
            continue
        raw = values.get(key, values.get(str(key).upper(), ""))
        payload = _field_payload(key, raw)
        if has_layout and account_field_meta(key) is None:
            payload["section"] = "Other"
        fields.append(payload)
    primary_raw = None
    if primary:
        primary_raw = values.get(primary, values.get(str(primary).upper()))
    is_active = _parse_stored(primary, primary_raw) if primary and primary_raw not in (None, "") else False
    return {
        "id": group,
        "scriptId": f"frostguard.{group}",
        "title": _group_title(group),
        "headerTitle": account_header_title(group),
        "description": _group_description(group),
        "isActive": bool(is_active) if primary else False,
        "hasToggle": primary is not None,
        "isCopy": False,
        "schedule": {
            "active": False,
            "last": "",
            "lastUsed": "",
            "lastUsedRelative": "",
            "daily": False,
            "hourly": False,
            "weekly": False,
            "rules": [],
            "rulesCount": 0,
        },
        "fields": fields,
        "cards": account_cards(group, channel),
    }


def _fill_account_defaults(
    workspace: Path,
    grouped: dict[str, dict[str, dict[str, str]]],
    channel: str | None = None,
) -> None:
    """Show workbench values stored only as workspace defaults on each account.

    Frostguard keeps some per-account fields, such as chest offset, on the
    global row until that account saves its own value. Those still belong on
    the account, not on Bot Settings.
    """
    shared: dict[str, dict[str, str]] = {}
    for key, raw in _global_config_rows(workspace).items():
        if _is_secret_key(key) or _is_hidden_setting(key) or _is_bot_setting(key):
            continue
        if channel is not None:
            from frostguard_account_pages import key_allowed, page_allowed

            if not key_allowed(key, channel):
                continue
        group = _group_of(key)
        if not _is_workbench_group(group):
            continue
        if channel is not None:
            from frostguard_account_pages import page_allowed

            if not page_allowed(group, channel):
                continue
        shared.setdefault(group, {})[key] = raw
    if not shared:
        return
    account_ids = set(grouped)
    for account in list_accounts(workspace):
        account_ids.add(account["id"])
    for account_id in account_ids:
        bucket = grouped.setdefault(account_id, {})
        for group, values in shared.items():
            dest = bucket.setdefault(group, {})
            for key, raw in values.items():
                dest.setdefault(key, raw)


def _grouped_config(workspace: Path, channel: str | None = None) -> dict[str, dict[str, dict[str, str]]]:
    """profile id -> group -> config_key -> raw value. Profile rows only."""
    try:
        conn = open_db_readonly(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        tables = {
            str(row[0])
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        if "config" not in tables:
            return {}
        rows = conn.execute(
            """
            SELECT profile_id, config_key, value
            FROM config
            WHERE profile_id IS NOT NULL
              AND config_key IS NOT NULL
            """
        ).fetchall()
    except sqlite3.Error as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()

    grouped: dict[str, dict[str, dict[str, str]]] = {}
    for profile_id, config_key, value in rows:
        key = str(config_key or "").strip()
        if not key or _is_secret_key(key) or _is_hidden_setting(key) or _is_bot_setting(key):
            continue
        account_id = str(profile_id).strip()
        if channel is not None:
            from frostguard_account_pages import key_allowed, page_allowed

            if not key_allowed(key, channel):
                continue
        group = _group_of(key)
        if not _is_workbench_group(group):
            continue
        if channel is not None:
            from frostguard_account_pages import page_allowed

            if not page_allowed(group, channel):
                continue
        grouped.setdefault(account_id, {}).setdefault(group, {})[key] = "" if value is None else str(value)
    _fill_account_defaults(workspace, grouped, channel)
    return grouped


def _known_keys(workspace: Path) -> set[str]:
    keys: set[str] = set()
    for groups in _grouped_config(workspace).values():
        for values in groups.values():
            keys.update(values.keys())
    return keys


def _store_value(key: str, raw: Any, *, sample: str | None) -> str:
    kind = _infer_type(key, sample if sample is not None else raw)
    if str(key).upper().endswith("_BOOL") or kind == "boolean":
        if isinstance(raw, str):
            flag = raw.strip().lower() in {"1", "true", "yes", "on"}
        else:
            flag = bool(raw)
        stored = "true" if flag else "false"
    elif kind == "number":
        text = str(raw).strip()
        if not _INT_RE.fullmatch(text):
            raise FrostguardSettingsError(f"{key} must be a whole number.")
        stored = str(int(text))
    else:
        stored = "" if raw is None else str(raw)
    if len(stored) > _VALUE_LIMIT:
        raise FrostguardSettingsError(f"{key} is longer than {_VALUE_LIMIT} characters.")
    return stored


def _write_values(workspace: Path, account_id: str, values: dict[str, Any]) -> None:
    _write_account_values(workspace, {account_id: values})


def _write_account_values(workspace: Path, pending: dict[str, dict[str, Any]]) -> None:
    if not pending:
        return
    existing = _grouped_config(workspace)
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        for account_id, values in pending.items():
            profile_key: int | str = int(account_id) if account_id.isdigit() else account_id
            current = {}
            for group_values in existing.get(account_id, {}).values():
                current.update(group_values)
            for key, raw in values.items():
                if not _KEY_RE.match(key):
                    raise FrostguardSettingsError(f"Unsupported Frostguard setting: {key}")
                stored = _store_value(key, raw, sample=current.get(key))
                updated = conn.execute(
                    """
                    UPDATE config
                    SET value = ?
                    WHERE profile_id = ?
                      AND config_key = ?
                    """,
                    (stored, profile_key, key),
                )
                if updated.rowcount:
                    continue
                next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM config").fetchone()[0]
                conn.execute(
                    """
                    INSERT INTO config (id, value, config_key, tp_config_id, profile_id)
                    VALUES (?, ?, ?, 2, ?)
                    """,
                    (int(next_id), stored, key, profile_key),
                )
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()


def _default_layout_value(key: str) -> str:
    from frostguard_account_pages import account_field_meta

    meta = account_field_meta(key) or {}
    options = list(meta.get("options") or [])
    if options:
        return str(options[0])
    upper = str(key or "").upper()
    if upper.endswith("_BOOL") or upper.startswith("BOOL_"):
        return "false"
    if upper.endswith(("_INT", "_LONG")) or upper.startswith("INT_"):
        return "0"
    return ""


def _with_layout_defaults(page_id: str, values: dict[str, str], channel: str | None) -> dict[str, str]:
    from frostguard_account_pages import account_page_toggle, account_sections, key_allowed

    filled = dict(values)
    present = {str(key).upper() for key in filled}
    wanted = [account_page_toggle(page_id)] if account_page_toggle(page_id) else []
    for _section, fields in account_sections(page_id):
        wanted.extend(key for key, _label, _beside in fields)
    for key in wanted:
        if not key or key.upper() in present:
            continue
        if key.upper() in _VIRTUAL_BEAR_KEYS:
            continue
        if channel is not None and not key_allowed(key, channel):
            continue
        filled[key] = _default_layout_value(key)
        present.add(key.upper())
    return filled


def _page_values(grouped: dict[str, dict[str, str]], page_id: str) -> dict[str, str]:
    from frostguard_account_pages import account_sections

    values = dict(grouped.get(page_id, {}))
    wanted = {
        key
        for _section, fields in account_sections(page_id)
        for key, _label, _beside in fields
    }
    if not wanted:
        return values
    present = {str(key).upper() for key in values}
    for group_values in grouped.values():
        for key, raw in group_values.items():
            if key.upper() in wanted and key.upper() not in present:
                values[key] = raw
                present.add(key.upper())
    return values


def _key_belongs_to_page(key: str, page_id: str) -> bool:
    from frostguard_account_pages import account_page_toggle, account_sections

    upper = str(key or "").strip().upper()
    if upper in _VIRTUAL_BEAR_KEYS and page_id == "bear-trap":
        return True
    if _group_of(key) == page_id:
        return True
    if account_page_toggle(page_id).upper() == upper:
        return True
    for _section, fields in account_sections(page_id):
        if any(field_key == upper for field_key, _label, _beside in fields):
            return True
    return False


def _bool_text(raw: Any) -> bool:
    return str(raw or "").strip().lower() in {"1", "true", "yes", "on"}


def _protection_label(enabled: Any, block: Any, pause: Any) -> str:
    if _bool_text(pause):
        return _PROTECTION_PAUSE
    if _bool_text(block):
        return _PROTECTION_BLOCK
    if enabled is not None and not _bool_text(enabled):
        return _PROTECTION_OFF
    return _PROTECTION_OFF if not _bool_text(block) and not _bool_text(pause) else _PROTECTION_BLOCK


def _with_virtual_fields(group: str, values: dict[str, str]) -> dict[str, str]:
    if group != "bear-trap":
        return values
    upper = {str(key).upper(): key for key in values}
    def raw(name: str) -> str:
        actual = upper.get(name)
        return "" if actual is None else str(values.get(actual, ""))

    values["BEAR_TRAP_TIMER_1_PROTECTION_STRING"] = values.get(
        "BEAR_TRAP_TIMER_1_PROTECTION_STRING",
        _protection_label(
            raw("BEAR_TRAP_TIMER_1_ENABLED_BOOL") if "BEAR_TRAP_TIMER_1_ENABLED_BOOL" in upper else None,
            raw("BEAR_TRAP_TIMER_1_BLOCK_RALLIES_BOOL"),
            raw("BEAR_TRAP_TIMER_1_PAUSE_ALL_TASKS_BOOL"),
        ),
    )
    values["BEAR_TRAP_TIMER_2_PROTECTION_STRING"] = values.get(
        "BEAR_TRAP_TIMER_2_PROTECTION_STRING",
        _protection_label(
            raw("BEAR_TRAP_TIMER_2_ENABLED_BOOL") if "BEAR_TRAP_TIMER_2_ENABLED_BOOL" in upper else None,
            raw("BEAR_TRAP_TIMER_2_BLOCK_RALLIES_BOOL"),
            raw("BEAR_TRAP_TIMER_2_PAUSE_ALL_TASKS_BOOL"),
        ),
    )
    values["BEAR_TRAP_PARTICIPATION_TRIGGER_STRING"] = (
        _TRIGGER_ICON if _bool_text(raw("BEAR_TRAP_ICON_PARTICIPATION_FALLBACK_BOOL")) else _TRIGGER_TIMER
    )
    return values


def _expand_virtual_fields(group: str, pending: dict[str, Any], current: dict[str, str]) -> dict[str, Any]:
    if group != "bear-trap":
        return pending
    expanded = dict(pending)
    for timer, protection_key, enabled_key, block_key, pause_key in (
        (
            1,
            "BEAR_TRAP_TIMER_1_PROTECTION_STRING",
            "BEAR_TRAP_TIMER_1_ENABLED_BOOL",
            "BEAR_TRAP_TIMER_1_BLOCK_RALLIES_BOOL",
            "BEAR_TRAP_TIMER_1_PAUSE_ALL_TASKS_BOOL",
        ),
        (
            2,
            "BEAR_TRAP_TIMER_2_PROTECTION_STRING",
            "BEAR_TRAP_TIMER_2_ENABLED_BOOL",
            "BEAR_TRAP_TIMER_2_BLOCK_RALLIES_BOOL",
            "BEAR_TRAP_TIMER_2_PAUSE_ALL_TASKS_BOOL",
        ),
    ):
        if protection_key not in expanded:
            continue
        mode = str(expanded.pop(protection_key) or "").strip()
        if mode == _PROTECTION_PAUSE:
            expanded[enabled_key] = True
            expanded[block_key] = True
            expanded[pause_key] = True
        elif mode == _PROTECTION_BLOCK:
            expanded[enabled_key] = True
            expanded[block_key] = True
            expanded[pause_key] = False
        else:
            expanded[enabled_key] = False
            expanded[block_key] = False
            expanded[pause_key] = False
        del timer
    if "BEAR_TRAP_PARTICIPATION_TRIGGER_STRING" in expanded:
        trigger = str(expanded.pop("BEAR_TRAP_PARTICIPATION_TRIGGER_STRING") or "").strip()
        expanded["BEAR_TRAP_ICON_PARTICIPATION_FALLBACK_BOOL"] = trigger == _TRIGGER_ICON
    return expanded


def _tag_assignments(conn: sqlite3.Connection, tables: set[str]) -> dict[str, list[dict[str, str]]]:
    if "profile_tags" not in tables or "profile_tag_assignments" not in tables:
        return {}
    rows = conn.execute(
        """
        SELECT a.profile_id, t.id, t.name, t.color
        FROM profile_tag_assignments a
        JOIN profile_tags t ON t.id = a.tag_id
        ORDER BY t.name COLLATE NOCASE
        """
    ).fetchall()
    mapped: dict[str, list[dict[str, str]]] = {}
    for profile_id, tag_id, name, color in rows:
        mapped.setdefault(str(profile_id), []).append(
            {"id": str(tag_id), "name": str(name or "").strip(), "color": str(color or "#388bfd")}
        )
    return mapped


def _profile_hours(workspace: Path, account_id: str) -> dict[str, Any]:
    try:
        conn = open_db_readonly(workspace)
    except (FileNotFoundError, sqlite3.Error, OSError):
        return {"weekday": "", "weekend": "", "available": False}
    try:
        rows = conn.execute(
            """
            SELECT profile_id, config_key, value
            FROM config
            WHERE config_key IN ('ACTIVE_HOURS_WEEKDAY_STRING', 'ACTIVE_HOURS_WEEKEND_STRING')
              AND (profile_id IS NULL OR CAST(profile_id AS TEXT) = ?)
            """,
            (str(account_id),),
        ).fetchall()
    except sqlite3.Error:
        return {"weekday": "", "weekend": "", "available": False}
    finally:
        conn.close()
    found = {"weekday": "", "weekend": "", "available": False}
    shared = {}
    own = {}
    for profile_id, key, value in rows:
        bucket = own if profile_id is not None else shared
        bucket[str(key)] = "" if value is None else str(value)
        found["available"] = True
    source = {**shared, **own}
    found["weekday"] = source.get("ACTIVE_HOURS_WEEKDAY_STRING", "")
    found["weekend"] = source.get("ACTIVE_HOURS_WEEKEND_STRING", "")
    return found


def _clean_hours(raw: Any) -> str:
    text = "" if raw is None else str(raw).strip()
    if text.lower() in {"all day", "allday"}:
        return ""
    if not _PROFILE_HOURS_RE.fullmatch(text):
        raise FrostguardSettingsError("Active hours must be blank for all day, or HH:MM-HH:MM.")
    return text


def _write_profile_columns(workspace: Path, account_id: str, fields: dict[str, Any]) -> None:
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(profiles)")}
        assignments = []
        values: list[Any] = []
        for column, value in fields.items():
            if column not in columns:
                continue
            assignments.append(f'"{column}" = ?')
            values.append(value)
        if not assignments:
            return
        profile_key: int | str = int(account_id) if str(account_id).isdigit() else account_id
        values.append(profile_key)
        updated = conn.execute(
            f'UPDATE profiles SET {", ".join(assignments)} WHERE id = ?',
            values,
        )
        if not updated.rowcount:
            raise FrostguardSettingsError(f"Account not found in Frostguard: {account_id}", status=404)
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()


def _write_profile_config(workspace: Path, account_id: str, values: dict[str, str]) -> None:
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        profile_key: int | str = int(account_id) if str(account_id).isdigit() else account_id
        for key, stored in values.items():
            updated = conn.execute(
                """
                UPDATE config
                SET value = ?
                WHERE profile_id = ?
                  AND config_key = ?
                """,
                (stored, profile_key, key),
            )
            if updated.rowcount:
                continue
            next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM config").fetchone()[0]
            conn.execute(
                """
                INSERT INTO config (id, value, config_key, tp_config_id, profile_id)
                VALUES (?, ?, ?, 2, ?)
                """,
                (int(next_id), stored, key, profile_key),
            )
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()


def _write_profile_tags(workspace: Path, account_id: str, tags: Any) -> None:
    names = []
    if isinstance(tags, str):
        names = [part.strip() for part in tags.split(",") if part.strip()]
    elif isinstance(tags, list):
        for item in tags:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
            else:
                name = str(item or "").strip()
            if name:
                names.append(name)
    else:
        raise FrostguardSettingsError("Tags must be a list of tag names.")
    try:
        conn = open_db_readwrite(workspace)
    except FileNotFoundError as exc:
        raise FrostguardSettingsError(str(exc), status=404) from exc
    except (sqlite3.Error, OSError) as exc:
        raise FrostguardSettingsError(str(exc), status=500) from exc
    try:
        tables = {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if "profile_tags" not in tables or "profile_tag_assignments" not in tables:
            raise FrostguardSettingsError("This Frostguard workspace has no profile tags.")
        profile_key: int | str = int(account_id) if str(account_id).isdigit() else account_id
        tag_ids = []
        for name in names:
            if len(name) > 40:
                raise FrostguardSettingsError("Tag names must be 40 characters or fewer.")
            row = conn.execute(
                "SELECT id FROM profile_tags WHERE name = ? COLLATE NOCASE",
                (name,),
            ).fetchone()
            if row is None:
                next_id = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM profile_tags").fetchone()[0]
                conn.execute(
                    "INSERT INTO profile_tags (id, color, name) VALUES (?, ?, ?)",
                    (int(next_id), "#388bfd", name),
                )
                tag_ids.append(int(next_id))
            else:
                tag_ids.append(int(row[0]))
        conn.execute("DELETE FROM profile_tag_assignments WHERE profile_id = ?", (profile_key,))
        for tag_id in tag_ids:
            conn.execute(
                "INSERT INTO profile_tag_assignments (profile_id, tag_id) VALUES (?, ?)",
                (profile_key, tag_id),
            )
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise FrostguardSettingsError(str(exc), status=500) from exc
    finally:
        conn.close()


def _add_profile_tag(workspace: Path, account_id: str, name: str) -> None:
    current = [item["name"] for item in read_profile(workspace, account_id).get("tags") or []]
    if name not in current:
        current.append(name)
    _write_profile_tags(workspace, account_id, current)
