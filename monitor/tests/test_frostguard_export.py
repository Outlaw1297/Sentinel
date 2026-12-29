import gzip
import io
import json
import sqlite3
import sys
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import frostguard_export
import frostguard_runs

NOW = datetime.now().replace(microsecond=0)
START = NOW - timedelta(hours=2)


def _runtime(when: datetime, message: str) -> str:
    return f"{when.astimezone().isoformat(timespec='milliseconds')} INFO  [main] TaskDispatcher - {message}\n"


def _account(when: datetime, level: str, message: str) -> str:
    return f"{when:%Y-%m-%d %H:%M:%S} [{level}] {message}\n"


def _shot(workspace: Path, category: str, owner: str, when: datetime) -> str:
    stamp = when.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S")
    relative = f"{category}/{owner}/{stamp}.000Z-shot.png"
    path = workspace / "logs" / "snapshot" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"png")
    return relative


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    logs = tmp_path / "logs"
    (logs / "archive").mkdir(parents=True)
    archive = logs / "archive" / f"frostguard.{START:%Y-%m-%d}.0.log.gz"
    archive.write_bytes(gzip.compress(_runtime(START, "Launching all queues").encode()))
    (logs / "frostguard.log").write_text(_runtime(NOW - timedelta(minutes=5), "tick"), encoding="utf-8")

    before = _shot(tmp_path, "warnings", "rick-1", START - timedelta(hours=1))
    warned = _shot(tmp_path, "intel", "rick-1", START + timedelta(minutes=10))
    routine = _shot(tmp_path, "intel", "archer-2", START + timedelta(minutes=20))
    (logs / "account_Rick_1.log").write_text(
        _account(START - timedelta(hours=1), "WARN", f"old snapshot=logs/snapshot/{before}")
        + _account(START + timedelta(minutes=10), "WARN", f"new snapshot=logs/snapshot/{warned}")
        + "  continued\n",
        encoding="utf-8",
    )
    (logs / "account_Archer_2.log").write_text(
        _account(START + timedelta(minutes=20), "INFO", f"routine snapshot=logs/snapshot/{routine}"),
        encoding="utf-8",
    )

    conn = sqlite3.connect(tmp_path / "frostguard.db")
    conn.execute(
        "CREATE TABLE task_run_history (profile_id int, profile_name text, task_name text, started_at int, "
        "finished_at int, outcome text, warning_count int, detail text, next_run_at int)"
    )
    rows = [
        (1, "Rick", "Old", START - timedelta(hours=1), "FAILED", 0, "before"),
        (1, "Rick", "Intel", START + timedelta(minutes=10), "COMPLETED", 1, "slow 12"),
        (2, "Archer", "Gather", START + timedelta(minutes=20), "COMPLETED", 0, None),
        (2, "Archer", "Gather", START + timedelta(minutes=30), "FAILED", 0, "boom"),
    ]
    for pid, name, task, done, outcome, warnings, detail in rows:
        finished = int(done.timestamp() * 1000)
        conn.execute(
            "INSERT INTO task_run_history VALUES (?,?,?,?,?,?,?,?,?)",
            (pid, name, task, finished - 30_000, finished, outcome, warnings, detail, None),
        )
    conn.commit()
    conn.close()
    frostguard_export._preview_cache.clear()
    return tmp_path


def _launched(when: datetime | None):
    return patch("frostguard_runs.process_started_at", return_value=when)


def test_current_run_stats_start_at_automation_launch(workspace: Path):
    with _launched(START - timedelta(hours=3)):
        stats = frostguard_runs.current_run_stats({}, workspace, running=True)
        history = frostguard_runs.current_run_history({}, workspace, "2", running=True)
    assert stats["window"] == "run"
    assert stats["run"]["startedAt"] == START.isoformat()
    assert stats["run"]["active"] is True
    assert stats["totals"]["runs"] == 3
    assert stats["totals"]["warned"] == 1
    assert sum(bucket["runs"] for bucket in stats["timeline"]) == 3
    assert [row["outcome"] for row in history["runs"]] == ["FAILED", "COMPLETED"]


def test_stopped_run_ends_when_workers_finish(workspace: Path):
    stop = START + timedelta(minutes=15)
    with (workspace / "logs" / "frostguard.log").open("w", encoding="utf-8") as handle:
        handle.write(_runtime(stop, "Stopping all queues"))
        handle.write(_runtime(stop + timedelta(seconds=5), "All 2 queue worker(s) terminated"))
    with _launched(START - timedelta(hours=3)):
        stats = frostguard_runs.current_run_stats({}, workspace, running=False)
    assert stats["run"]["endedAt"] == (stop + timedelta(seconds=5)).isoformat()
    assert stats["totals"]["runs"] == 1


def test_current_run_falls_back_to_uptime(tmp_path: Path):
    opened = NOW - timedelta(minutes=40)
    with _launched(opened):
        run = frostguard_runs.current_run({}, tmp_path, running=False, now=NOW)
    assert run["source"] == "uptime"
    assert run["start"] == opened
    with _launched(None), pytest.raises(LookupError):
        frostguard_runs.current_run({}, tmp_path, now=NOW)


def test_slice_log_finds_range_in_large_files():
    lines = [_account(START + timedelta(seconds=i), "INFO", "x" * 80) for i in range(3000)]
    data = "".join(lines).encode()
    sliced = frostguard_export.slice_log(data, START + timedelta(seconds=1000), START + timedelta(seconds=1009))
    assert sliced.decode().splitlines() == [line.rstrip("\n") for line in lines[1000:1010]]


def test_slice_log_masks_bot_tokens():
    token = "123456789:" + "A" * 35
    data = _account(START, "INFO", f"token {token}").encode()
    assert frostguard_export.slice_log(data, START, NOW).endswith(b"token [redacted]\n")


def _zip(workspace: Path, account: str = "", **options) -> zipfile.ZipFile:
    data = b"".join(frostguard_export.stream_export(workspace, START, NOW, account, **options))
    archive = zipfile.ZipFile(io.BytesIO(data))
    assert archive.testzip() is None
    return archive


def test_export_preview_and_issue_zip(workspace: Path):
    preview = frostguard_export.preview_export(workspace, START, NOW)
    assert preview["logFiles"] == 3
    assert preview["screenshots"] == 2
    assert preview["issueScreenshots"] == 1

    archive = _zip(workspace)
    names = archive.namelist()
    assert "logs/frostguard.log" in names
    assert "task-runs.csv" in names
    rick = archive.read("logs/account_Rick_1.log").decode()
    assert "old" not in rick and "continued" in rick
    shots = [name for name in names if name.startswith("screenshots/")]
    assert len(shots) == 1 and "rick-1" in shots[0]
    assert json.loads(archive.read("export.json"))["screenshots"] == 1


def test_export_for_one_account_and_screenshots_only(workspace: Path):
    names = _zip(workspace, "2", screenshots="all").namelist()
    assert "logs/account_Archer_2.log" in names
    assert "logs/frostguard.log" not in names
    assert "logs/account_Rick_1.log" not in names

    only = _zip(workspace, include_logs=False, screenshots="all").namelist()
    assert not any(name.startswith("logs/") for name in only)
    assert len([name for name in only if name.startswith("screenshots/")]) == 2


def test_export_and_current_run_routes(workspace: Path):
    from fastapi.testclient import TestClient

    import app as monitor

    client = TestClient(monitor.app)
    with (
        patch.object(monitor, "detect_bot_provider", return_value="frostguard"),
        patch("frostguard_workspace.resolve_workspace", return_value=workspace),
        patch("frostguard_bridge.automation_running", return_value=True),
        _launched(START - timedelta(hours=3)),
    ):
        stats = client.get("/api/frostguard/run-stats?window=run")
        assert stats.status_code == 200 and stats.json()["totals"]["runs"] == 3
        history = client.get("/api/frostguard/run-history?window=run&limit=2")
        assert len(history.json()["runs"]) == 2

        preview = client.get("/api/frostguard/export/preview?window=run&accountId=1")
        assert preview.status_code == 200 and preview.json()["run"]["active"] is True

        download = client.get("/api/frostguard/export?window=run&screenshots=all")
        assert download.status_code == 200
        assert "attachment" in download.headers["content-disposition"]
        assert "export.json" in zipfile.ZipFile(io.BytesIO(download.content)).namelist()

        assert client.get("/api/frostguard/export?window=1y").status_code == 400
        assert client.get("/api/frostguard/export?logs=false&screenshots=none").status_code == 400
        assert client.get("/api/frostguard/export/preview?accountId=x").status_code == 400
