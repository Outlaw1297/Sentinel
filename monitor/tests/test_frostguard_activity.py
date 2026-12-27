import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frostguard_activity import list_snapshots, profile_activity, resolve_snapshot, snapshot_detail
from frostguard_dashboard import _attach_profile_activity


def _ms(text: str) -> int:
    return int(datetime.fromisoformat(text).timestamp() * 1000)


def _history_db(workspace: Path) -> None:
    conn = sqlite3.connect(workspace / "frostguard.db")
    conn.execute(
        "CREATE TABLE task_run_history (id text, profile_id int, task_name text, started_at int, "
        "finished_at int, next_run_at int, outcome text, warning_count int)"
    )
    rows = [
        ("a", 1, "Intel", "2026-12-26T23:00:00", None, "FAILED", 0),
        ("b", 1, "Intel", "2026-12-27T08:00:00", "2026-12-27T09:00:00", "COMPLETED", 0),
        ("c", 1, "Intel", "2026-12-27T09:00:00", "2026-12-27T13:00:00", "COMPLETED", 2),
        ("d", 1, "Gather", "2026-12-27T10:00:00", "2026-12-27T12:00:00", "FAILED", 0),
    ]
    for rid, pid, task, done, nxt, outcome, warn in rows:
        conn.execute(
            "INSERT INTO task_run_history VALUES (?,?,?,?,?,?,?,?)",
            (rid, pid, task, _ms(done), _ms(done), _ms(nxt) if nxt else None, outcome, warn),
        )
    conn.commit()
    conn.close()


def test_history_counts_today_and_finds_last_and_next_run(tmp_path: Path):
    _history_db(tmp_path)
    info = profile_activity(tmp_path, ["1"], now=datetime(2026, 12, 27, 11))["1"]
    assert info["runsToday"] == 3
    assert info["errorsToday"] == 1
    assert info["warningsToday"] == 1
    assert info["lastRunAt"] == "2026-12-27T10:00:00"
    assert info["lastRunTask"] == "Gather"
    assert info["scheduledRunAt"] == "2026-12-27T12:00:00"
    assert info["scheduledTask"] == "Gather"


def test_live_queue_time_wins_over_history(tmp_path: Path):
    _history_db(tmp_path)
    row = {"id": "1", "active": True, "logStats": {}, "nextTask": "Intel", "nextTaskAt": "2026-12-27T11:30:00"}
    _attach_profile_activity(tmp_path, [row])
    assert row["nextRunAt"] == "2026-12-27T11:30:00"
    assert row["nextRunSource"] == "queue"


def test_account_log_counts_without_history(tmp_path: Path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "account_Rick_1.log").write_text(
        "2026-12-26 10:00:00 [ERROR] old\n2026-12-27 10:00:00 [ERROR] new\n2026-12-27 10:00:01 [WARN] w\n",
        encoding="utf-8",
    )
    info = profile_activity(tmp_path, ["1"], now=datetime(2026, 12, 27, 11))["1"]
    assert (info["errorsToday"], info["warningsToday"]) == (1, 1)


def _snapshots(workspace: Path) -> None:
    root = workspace / "logs" / "snapshot"
    for rel in ("warnings/rick-1/20261227T180000.000Z-warning.png", "intel/archer-2/20261227T190000.000Z-missing.png"):
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"png")


def test_snapshot_listing_filters_newest_first(tmp_path: Path):
    _snapshots(tmp_path)
    listing = list_snapshots(tmp_path, fresh=True)
    assert [item["profileId"] for item in listing["items"]] == ["2", "1"]
    assert list_snapshots(tmp_path, profile_id="1")["total"] == 1
    assert list_snapshots(tmp_path, category="intel")["items"][0]["label"] == "missing"
    assert list_snapshots(tmp_path, query="warning")["total"] == 1


def test_snapshot_detail_finds_log_line(tmp_path: Path):
    _snapshots(tmp_path)
    rel = "warnings/rick-1/20261227T180000.000Z-warning.png"
    (tmp_path / "logs" / "account_Rick_1.log").write_text(
        f"2026-12-27 11:00:00 [WARN] IntelRoutine: Rick - Button not found snapshot=logs/snapshot/{rel}\n",
        encoding="utf-8",
    )
    detail = snapshot_detail(tmp_path, rel)
    assert detail["log"]["level"] == "WARN"
    assert detail["log"]["message"] == "IntelRoutine: Rick - Button not found"


@pytest.mark.parametrize("bad", ["../secret.png", "/etc/passwd", "C:/x.png", "warnings/rick-1/notes.txt"])
def test_snapshot_paths_stay_inside_folder(tmp_path: Path, bad: str):
    _snapshots(tmp_path)
    (tmp_path / "logs" / "secret.png").write_bytes(b"x")
    (tmp_path / "logs" / "snapshot" / "warnings" / "rick-1" / "notes.txt").write_text("x")
    with pytest.raises(FileNotFoundError):
        resolve_snapshot(tmp_path, bad)
