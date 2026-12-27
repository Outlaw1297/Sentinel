"""Unit tests for Frostguard workspace helpers (RO + optional user-DB writers)."""

from __future__ import annotations

import hashlib
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from frostguard_workspace import (
    add_profile_for_instance,
    default_local_port,
    default_workspace_root,
    list_incidents,
    list_profiles,
    list_tasks,
    open_db_readonly,
    read_watcher_props,
    recent_log_paths,
    reset_db_backup_state_for_tests,
    resolve_workspace,
    set_profile_enabled,
    set_task_enabled,
    tail_log_file,
    upsert_profile,
    workspace_channel,
    workspace_identity,
    workspace_status,
)


def test_default_workspace_root_stable():
    root = default_workspace_root(channel="stable")
    assert root.name == "default"
    assert "stable" in root.parts
    assert root.parts[-3:] == ("workspaces", "stable", "default")


def test_resolve_workspace_override(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    resolved = resolve_workspace({"frostguard_workspace": str(workspace)})
    assert resolved == workspace.resolve()


def test_custom_workspace_folder_is_the_identity_channel(tmp_path: Path):
    root = tmp_path / ".frostguard" / "workspaces" / "nightly_dev" / "default"
    root.mkdir(parents=True)
    config = {"frostguard_channel": "nightly_dev", "frostguard_workspace": str(root)}
    assert resolve_workspace(config) == root.resolve()
    assert workspace_channel(config) == "nightly_dev"
    assert workspace_identity(workspace_channel(config), root) == workspace_identity("nightly_dev", root.resolve())


def test_workspace_identity_matches_channel_newline_root(tmp_path: Path):
    root = (tmp_path / "frost").resolve()
    root.mkdir()
    expected = hashlib.sha256(f"stable\n{root}".encode("utf-8")).hexdigest()
    assert workspace_identity("stable", root) == expected


def test_default_local_port_range():
    identity = "abcdef0123456789" + ("0" * 48)
    port = default_local_port(identity)
    assert 20000 <= port < 60000
    assert port == 20000 + (int("abcdef01", 16) % 40000)


def test_read_watcher_props_and_status(tmp_path: Path):
    workspace = tmp_path / "default"
    watcher = workspace / "watcher"
    watcher.mkdir(parents=True)
    (watcher / "telegram-watcher.properties").write_text(
        "token=SECRET-TOKEN-DO-NOT-LOG\n"
        "chatId=123456789\n"
        "localPort=23456\n"
        "botJarPath=C:\\\\Games\\\\Frostguard\\\\bot.jar\n",
        encoding="utf-8",
    )
    (workspace / "frostguard.lock").write_text("1", encoding="utf-8")
    (workspace / "frostguard.db").write_bytes(b"")  # presence only for status

    props = read_watcher_props(workspace)
    assert props["token"] == "SECRET-TOKEN-DO-NOT-LOG"
    assert props["chatId"] == "123456789"
    assert props["localPort"] == 23456
    assert props["botJarPath"] == "C:\\Games\\Frostguard\\bot.jar"

    status = workspace_status(workspace, channel="stable")
    assert status["lockPresent"] is True
    assert status["dbPresent"] is True
    assert status["watcherConfigured"] is True
    assert status["localPort"] == 23456
    assert status["identity"] == workspace_identity("stable", workspace.resolve())
    # Ensure status dict itself does not include the token.
    assert "token" not in status
    assert "SECRET" not in str(status)


def test_read_watcher_props_unescapes_java_properties(tmp_path: Path):
    workspace = tmp_path / "default"
    watcher = workspace / "watcher"
    watcher.mkdir(parents=True)
    (watcher / "telegram-watcher.properties").write_text(
        "botJarPath=C\\:\\\\Users\\\\dalto\\\\AppData\\\\Local\\\\Frostguard\\\\app\\\\bot.jar\n"
        "token=123\\:ABC\n"
        "localPort=59075\n",
        encoding="utf-8",
    )
    props = read_watcher_props(workspace)
    assert props["botJarPath"] == r"C:\Users\dalto\AppData\Local\Frostguard\app\bot.jar"
    assert props["token"] == "123:ABC"
    assert props["localPort"] == 59075
    assert "chatId" not in props


def test_list_profiles_from_sqlite(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    db_path = workspace / "frostguard.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE Profile ("
        "id INTEGER PRIMARY KEY, name TEXT, enabled INTEGER, emulatorNumber INTEGER)"
    )
    conn.execute("INSERT INTO Profile VALUES (1, 'Rick', 1, 0)")
    conn.execute("INSERT INTO Profile VALUES (2, 'Morty', 0, 3)")
    conn.commit()
    conn.close()

    profiles = list_profiles(workspace)
    assert len(profiles) == 2
    by_name = {row["name"]: row for row in profiles}
    assert by_name["Rick"]["active"] is True
    assert by_name["Rick"]["instanceId"] == 0
    assert by_name["Morty"]["enabled"] is False
    assert by_name["Morty"]["instanceId"] == 3


def test_list_profiles_reads_frostguard3_snake_case(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    db_path = workspace / "frostguard.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE profiles ("
        "id integer primary key, enabled boolean not null, character_name varchar(255), "
        "emulator_number varchar(255) not null, profile_name varchar(255) not null)"
    )
    conn.execute(
        "INSERT INTO profiles (id, enabled, character_name, emulator_number, profile_name) "
        "VALUES (21, 1, 'Chief', '10', 'MainA')"
    )
    conn.commit()
    conn.close()

    profiles = list_profiles(workspace)
    assert len(profiles) == 1
    assert profiles[0]["name"] == "MainA"
    assert profiles[0]["emulatorNumber"] == 10
    assert profiles[0]["enabled"] is True


def test_list_tasks_reads_tp_daily_task(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute("CREATE TABLE tp_daily_task (id integer primary key, task_name varchar(255) not null)")
    conn.execute("INSERT INTO tp_daily_task VALUES (1, 'Hero Recruitment')")
    conn.commit()
    conn.close()

    tasks = list_tasks(workspace)
    assert tasks[0]["name"] == "Hero Recruitment"
    assert tasks[0]["id"] == "1"


def test_list_incidents_empty_without_table(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute("CREATE TABLE Profile (id INTEGER PRIMARY KEY, name TEXT)")
    conn.commit()
    conn.close()
    assert list_incidents(workspace) == []


def test_open_db_readonly(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    db_path = workspace / "frostguard.db"
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE Profile (id INTEGER PRIMARY KEY, name TEXT)")
    conn.execute("INSERT INTO Profile VALUES (1, 'A')")
    conn.commit()
    conn.close()

    ro = open_db_readonly(workspace)
    try:
        row = ro.execute("SELECT name FROM Profile").fetchone()
        assert row[0] == "A"
    finally:
        ro.close()


def test_recent_log_paths_and_tail(tmp_path: Path):
    workspace = tmp_path / "ws"
    logs = workspace / "logs"
    logs.mkdir(parents=True)
    path = logs / "account_1.log"
    path.write_text("line1\nline2\nline3\n", encoding="utf-8")
    assert recent_log_paths(workspace) == [path]
    assert tail_log_file(path, max_lines=2) == ["line2", "line3"]


def test_set_profile_enabled_writes_and_backs_up(tmp_path: Path):
    reset_db_backup_state_for_tests()
    workspace = tmp_path / "ws"
    workspace.mkdir()
    db_path = workspace / "frostguard.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE Profile ("
        "id INTEGER PRIMARY KEY, name TEXT, enabled INTEGER, emulatorNumber INTEGER)"
    )
    conn.execute("INSERT INTO Profile VALUES (1, 'Rick', 1, 0)")
    conn.commit()
    conn.close()

    result = set_profile_enabled(workspace, "1", False)
    assert result["ok"] is True
    assert result["enabled"] is False
    assert (workspace / "frostguard.db.bak").is_file()

    profiles = list_profiles(workspace)
    assert profiles[0]["enabled"] is False
    assert profiles[0]["active"] is False


def test_upsert_and_add_profile_for_instance(tmp_path: Path):
    reset_db_backup_state_for_tests()
    workspace = tmp_path / "ws"
    workspace.mkdir()
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute(
        "CREATE TABLE Profile ("
        "id INTEGER PRIMARY KEY, name TEXT, enabled INTEGER, emulatorNumber INTEGER)"
    )
    conn.commit()
    conn.close()

    inserted = add_profile_for_instance(workspace, instance_index=4, name="Delta", profile_id=40)
    assert inserted["ok"] is True
    assert inserted["action"] == "insert"

    updated = upsert_profile(workspace, {"id": 40, "enabled": False, "emulatorNumber": 5})
    assert updated["ok"] is True
    assert updated["action"] == "update"

    by_id = {row["id"]: row for row in list_profiles(workspace)}
    assert by_id["40"]["name"] == "Delta"
    assert by_id["40"]["enabled"] is False
    assert by_id["40"]["instanceId"] == 5


def test_list_tasks_when_present(tmp_path: Path):
    workspace = tmp_path / "ws"
    workspace.mkdir()
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute(
        "CREATE TABLE Task (id INTEGER PRIMARY KEY, name TEXT, status TEXT, enabled INTEGER)"
    )
    conn.execute("INSERT INTO Task VALUES (1, 'Gather', 'executing', 1)")
    conn.execute("INSERT INTO Task VALUES (2, 'Idle', 'idle', 1)")
    conn.commit()
    conn.close()

    tasks = list_tasks(workspace)
    assert len(tasks) == 2
    by_name = {row["name"]: row for row in tasks}
    assert by_name["Gather"]["executing"] is True
    assert by_name["Idle"]["executing"] is False


def test_set_task_enabled_writes_user_db(tmp_path: Path):
    reset_db_backup_state_for_tests()
    workspace = tmp_path / "ws"
    workspace.mkdir()
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute(
        "CREATE TABLE Task (id INTEGER PRIMARY KEY, name TEXT, status TEXT, enabled INTEGER)"
    )
    conn.execute("INSERT INTO Task VALUES (9, 'Arena', 'idle', 1)")
    conn.commit()
    conn.close()

    result = set_task_enabled(workspace, "9", False)
    assert result["ok"] is True
    assert result["enabled"] is False
    tasks = {row["id"]: row for row in list_tasks(workspace)}
    assert tasks["9"]["enabled"] is False


def test_bridge_chat_id_falls_back_to_global_config(tmp_path: Path, monkeypatch):
    workspace = tmp_path / "ws"
    watcher = workspace / "watcher"
    watcher.mkdir(parents=True)
    (watcher / "telegram-watcher.properties").write_text(
        "token=123\\:ABC\nlocalPort=23456\n",
        encoding="utf-8",
    )
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute(
        "CREATE TABLE config (id integer, value text, config_key text, tp_config_id integer, profile_id integer)"
    )
    conn.execute(
        "INSERT INTO config (id, value, config_key, tp_config_id, profile_id) "
        "VALUES (1, '4242', 'TELEGRAM_ALLOWED_CHAT_ID_STRING', 1, NULL)"
    )
    conn.commit()
    conn.close()
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "empty-local"))

    from frostguard_bridge import resolve_bridge_endpoint, resolve_frostguard_exe

    endpoint = resolve_bridge_endpoint(
        {"frostguard_workspace": str(workspace), "frostguard_channel": "stable"}
    )
    assert endpoint["chatId"] == "4242"
    assert endpoint["port"] == 23456

    install = tmp_path / "Frostguard"
    install.mkdir()
    exe = install / "Frostguard.exe"
    exe.write_bytes(b"")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    found = resolve_frostguard_exe(
        {"frostguard_workspace": str(workspace), "frostguard_channel": "stable"}
    )
    assert found == exe


def test_nightly_is_a_separate_application(tmp_path: Path, monkeypatch):
    local = tmp_path / "Local"
    stable = local / "Frostguard" / "Frostguard.exe"
    nightly = local / "Frostguard Nightly" / "Frostguard Nightly.exe"
    stable.parent.mkdir(parents=True)
    nightly.parent.mkdir(parents=True)
    stable.write_bytes(b"stable")
    nightly.write_bytes(b"nightly")
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    home = tmp_path / "home"

    def _workspace_root(*, channel: str = "stable") -> Path:
        return home / ".frostguard" / "workspaces" / channel / "default"

    monkeypatch.setattr("frostguard_workspace.default_workspace_root", _workspace_root)
    stable_workspace = _workspace_root(channel="stable")
    stable_workspace.mkdir(parents=True)

    from frostguard_bridge import frostguard_process_name, launch_frostguard_exe, resolve_frostguard_exe

    nightly_cfg = {
        "frostguard_channel": "nightly",
        "frostguard_exe": str(stable),
        "frostguard_process_name": "Frostguard",
        "frostguard_workspace": str(stable_workspace),
    }
    assert resolve_frostguard_exe(nightly_cfg) == nightly
    assert launch_frostguard_exe(nightly_cfg) == nightly
    assert frostguard_process_name(nightly_cfg) == "Frostguard Nightly"
    assert resolve_workspace(nightly_cfg) == _workspace_root(channel="nightly").resolve()

    stable_cfg = {
        "frostguard_channel": "stable",
        "frostguard_exe": str(nightly),
        "frostguard_process_name": "Frostguard Nightly",
        "frostguard_workspace": str(tmp_path / ".frostguard" / "workspaces" / "nightly" / "default"),
    }
    assert launch_frostguard_exe(stable_cfg) == stable
    assert frostguard_process_name(stable_cfg) == "Frostguard"
    assert resolve_workspace(stable_cfg) == _workspace_root(channel="stable").resolve()

    dev = local / "Frostguard Nightly Dev" / "Frostguard Nightly Dev.exe"
    dev.parent.mkdir()
    dev.write_bytes(b"dev")
    dev_cfg = {
        "frostguard_channel": "nightly_dev",
        "frostguard_exe": str(stable),
        "frostguard_process_name": "Frostguard",
        "frostguard_workspace": str(stable_workspace),
    }
    assert resolve_frostguard_exe(dev_cfg) == dev
    assert launch_frostguard_exe(dev_cfg) == dev
    assert frostguard_process_name(dev_cfg) == "Frostguard Nightly Dev"
    assert resolve_workspace(dev_cfg) == _workspace_root(channel="nightly_dev").resolve()

    custom = tmp_path / "custom-nightly"
    custom.mkdir()
    kept = resolve_workspace(
        {"frostguard_channel": "nightly", "frostguard_workspace": str(custom)}
    )
    assert kept == custom.resolve()
