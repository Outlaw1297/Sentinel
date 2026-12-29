"""Frostguard automation run boundaries and run statistics for the current run."""

from __future__ import annotations

import gzip
import math
import re
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from frostguard_activity import _epoch_ms, _tables

RETENTION_DAYS = 7
MAX_ISSUES = 12
WINDOWS = ("run", "24h", "3d", "7d")
_FIXED_WINDOWS = {"24h": (60, 24), "3d": (360, 12), "7d": (1440, 7)}
_BUCKET_CHOICES = (5, 10, 15, 30, 60, 120, 180, 240, 360, 720, 1440)
_CATEGORIES = ("clean", "warned", "preempted", "cooldown", "failed")
_ARCHIVE_RE = re.compile(r"^frostguard\.(?P<day>\d{4}-\d{2}-\d{2})\.(?P<index>\d+)\.log\.gz$")
_TERMINATED_RE = re.compile(rb"All \d+ queue worker\(s\) terminated")

_scan_lock = threading.Lock()
_archive_events: dict[tuple[str, float, int], list[tuple[str, datetime]]] = {}


def _local(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000)


def _ms(value: datetime) -> int:
    return int(value.timestamp() * 1000)


def _iso(value: datetime) -> str:
    return value.isoformat(timespec="seconds")


def runtime_log_files(workspace: Path) -> list[tuple[Path, str]]:
    """Runtime logs oldest first, each with the day it was archived (empty for the live log)."""
    logs = Path(workspace) / "logs"
    archived: list[tuple[str, int, Path]] = []
    for path in (logs / "archive").glob("frostguard.*.log.gz"):
        match = _ARCHIVE_RE.match(path.name)
        if match:
            archived.append((match.group("day"), int(match.group("index")), path))
    files = [(path, day) for day, _, path in sorted(archived)]
    live = logs / "frostguard.log"
    if live.is_file():
        files.append((live, ""))
    return files


def read_log_bytes(path: Path) -> bytes:
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rb") as handle:
            return handle.read()
    except (OSError, EOFError):
        return b""


def _line_time(line: bytes) -> datetime | None:
    stamp = line.split(b" ", 1)[0].decode("ascii", errors="ignore")
    try:
        value = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if value.tzinfo is not None:
        value = value.astimezone().replace(tzinfo=None)
    return value


def _events_in(data: bytes) -> list[tuple[str, datetime]]:
    events: list[tuple[str, datetime]] = []
    for marker, kind in (
        (b"TaskDispatcher - Launching all queues", "start"),
        (b"TaskDispatcher - Stopping all queues", "stop"),
        (b"TaskDispatcher - All ", "stopped"),
    ):
        index = data.find(marker)
        while index >= 0:
            start = data.rfind(b"\n", 0, index) + 1
            end = data.find(b"\n", index)
            line = data[start : end if end >= 0 else len(data)]
            if kind != "stopped" or _TERMINATED_RE.search(line):
                when = _line_time(line)
                if when:
                    events.append((kind, when))
            index = data.find(marker, index + len(marker))
    events.sort(key=lambda event: event[1])
    return events


def _file_events(path: Path, archived: bool) -> list[tuple[str, datetime]]:
    if not archived:
        return _events_in(read_log_bytes(path))
    try:
        stat = path.stat()
    except OSError:
        return []
    key = (str(path), stat.st_mtime, stat.st_size)
    with _scan_lock:
        cached = _archive_events.get(key)
    if cached is not None:
        return cached
    events = _events_in(read_log_bytes(path))
    with _scan_lock:
        _archive_events[key] = events
    return events


def find_automation_run(workspace: Path, *, now: datetime | None = None) -> tuple[datetime | None, datetime | None]:
    """Start and stop of the most recent automation run recorded in the runtime logs."""
    now = now or datetime.now()
    oldest = (now - timedelta(days=RETENTION_DAYS)).date().isoformat()
    later: list[tuple[str, datetime]] = []
    for path, day in reversed(runtime_log_files(workspace)):
        if day and day < oldest:
            break
        events = _file_events(path, bool(day))
        for position in range(len(events) - 1, -1, -1):
            kind, when = events[position]
            if kind != "start":
                continue
            after = events[position + 1 :] + later
            stop = next((moment for name, moment in after if name == "stop"), None)
            if stop is not None:
                done = next((moment for name, moment in after if name == "stopped" and moment >= stop), None)
                if done is not None and done - stop < timedelta(minutes=5):
                    stop = done
            return when, stop
        later = events + later
    return None, None


def process_started_at(config: dict[str, Any]) -> datetime | None:
    """When the running Frostguard process started, which its Uptime label counts from."""
    import psutil

    from frostguard_bridge import process_pids

    starts: list[float] = []
    for pid in process_pids(config):
        try:
            starts.append(psutil.Process(pid).create_time())
        except (psutil.Error, OSError):
            continue
    return datetime.fromtimestamp(min(starts)) if starts else None


def current_run(
    config: dict[str, Any],
    workspace: Path,
    *,
    running: bool | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now()
    started, stopped = find_automation_run(workspace, now=now)
    launched = process_started_at(config)
    source = "automation"
    if started is None:
        if launched is None:
            raise LookupError("No Frostguard automation run was found. Start the bot and try again.")
        started, stopped, source = launched, None, "uptime"
    restarted = launched is not None and launched > started
    if running:
        if restarted:
            # The new process is running automation, but its start line is not on disk yet.
            started, source = launched, "uptime"
        stopped = None
    elif stopped is None and source == "automation" and (restarted or running is False or launched is None):
        # Frostguard stopped or restarted without logging a stop for this run.
        stopped = _last_finish_between(workspace, started, launched if restarted else now) or started
    ended = min(stopped, now) if stopped else now
    return {
        "start": started,
        "end": max(started, ended),
        "active": bool(running) if running is not None else stopped is None and launched is not None,
        "source": source,
        "appStartedAt": launched,
    }


def _last_finish_between(workspace: Path, start: datetime, end: datetime) -> datetime | None:
    from frostguard_workspace import open_db_readonly

    try:
        conn = open_db_readonly(workspace)
    except (OSError, sqlite3.Error):
        return None
    try:
        if "task_run_history" not in _tables(conn):
            return None
        row = conn.execute(
            "SELECT MAX(finished_at) FROM task_run_history WHERE finished_at >= ? AND finished_at <= ?",
            (_ms(start), _ms(end)),
        ).fetchone()
        value = _epoch_ms(row[0]) if row else None
        return _local(value) if value else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def fixed_window_start(window: str, now: datetime) -> datetime:
    """Same aligned start Frostguard uses for its 24h, 3d and 7d ranges."""
    minutes, count = _FIXED_WINDOWS[window]
    return _align(now, minutes) - timedelta(minutes=minutes * (count - 1))


def _align(value: datetime, minutes: int) -> datetime:
    midnight = value.replace(hour=0, minute=0, second=0, microsecond=0)
    offset = int((value - midnight).total_seconds() // 60)
    return midnight + timedelta(minutes=offset - offset % minutes)


def window_range(
    config: dict[str, Any],
    workspace: Path,
    window: str,
    *,
    running: bool | None = None,
    now: datetime | None = None,
) -> tuple[datetime, datetime, dict[str, Any] | None]:
    now = now or datetime.now()
    if window == "run":
        run = current_run(config, workspace, running=running, now=now)
        return run["start"], run["end"], run
    if window not in _FIXED_WINDOWS:
        raise ValueError("window must be run, 24h, 3d or 7d")
    return fixed_window_start(window, now), now, None


def load_runs(workspace: Path, start: datetime, end: datetime, account_id: str = "") -> list[dict[str, Any]]:
    from frostguard_workspace import open_db_readonly

    conn = open_db_readonly(workspace)
    try:
        if "task_run_history" not in _tables(conn):
            raise LookupError("This Frostguard workspace has no task run history.")
        columns = {str(row[1]) for row in conn.execute("PRAGMA table_info(task_run_history)")}
        name = "profile_name" if "profile_name" in columns else "CAST(profile_id AS TEXT)"
        detail = "detail" if "detail" in columns else "NULL"
        query = (
            f"SELECT profile_id, {name}, task_name, started_at, finished_at, outcome, warning_count, "
            f"{detail}, next_run_at FROM task_run_history WHERE finished_at >= ? AND finished_at <= ?"
        )
        params: list[Any] = [_ms(start), _ms(end)]
        if account_id:
            query += " AND profile_id = ?"
            params.append(int(account_id))
        query += " ORDER BY finished_at ASC, started_at ASC"
        runs = []
        for row in conn.execute(query, params):
            finished = _epoch_ms(row[4])
            if finished is None:
                continue
            started = _epoch_ms(row[3]) or finished
            runs.append(
                {
                    "accountId": int(row[0]),
                    "accountName": str(row[1] or ""),
                    "taskName": str(row[2] or ""),
                    "started": started,
                    "finished": finished,
                    "outcome": str(row[5] or ""),
                    "warningCount": int(row[6] or 0),
                    "detail": row[7],
                    "next": _epoch_ms(row[8]),
                }
            )
        return runs
    finally:
        conn.close()


def _category(run: dict[str, Any]) -> str:
    outcome = run["outcome"]
    if outcome == "COMPLETED":
        return "warned" if run["warningCount"] > 0 else "clean"
    key = outcome.lower()
    return key if key in _CATEGORIES else "failed"


class _Tally:
    def __init__(self) -> None:
        self.runs = 0
        self.counts = dict.fromkeys(_CATEGORIES, 0)
        self.busy = 0
        self.longest = 0
        self.last: int | None = None

    def add(self, run: dict[str, Any]) -> None:
        self.runs += 1
        self.counts[_category(run)] += 1
        seconds = max(0, (run["finished"] - run["started"]) // 1000)
        self.busy += seconds
        self.longest = max(self.longest, seconds)
        if self.last is None or run["finished"] > self.last:
            self.last = run["finished"]

    def payload(self) -> dict[str, Any]:
        data: dict[str, Any] = {"runs": self.runs, **self.counts}
        data["busySeconds"] = self.busy
        data["averageSeconds"] = math.floor(self.busy / self.runs + 0.5) if self.runs else 0
        data["maxSeconds"] = self.longest
        if self.last is not None:
            data["lastFinishedAt"] = _iso(_local(self.last))
        return data


def _issue_key(detail: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[0-9]+", "#", detail.lower()))


def summarize(runs: list[dict[str, Any]], start: datetime, end: datetime) -> dict[str, Any]:
    span = max(1.0, (end - start).total_seconds() / 60)
    minutes = next((choice for choice in _BUCKET_CHOICES if span / choice <= 24), _BUCKET_CHOICES[-1])
    first = _align(start, minutes)
    count = int((end - first).total_seconds() // (minutes * 60)) + 1
    buckets = [_Tally() for _ in range(max(1, count))]
    totals = _Tally()
    tasks: dict[str, _Tally] = {}
    accounts: dict[int, _Tally] = {}
    names: dict[int, str] = {}
    issues: dict[tuple[str, str, str], dict[str, Any]] = {}

    for run in runs:
        finished = _local(run["finished"])
        totals.add(run)
        index = min(len(buckets) - 1, max(0, int((finished - first).total_seconds() // (minutes * 60))))
        buckets[index].add(run)
        tasks.setdefault(run["taskName"], _Tally()).add(run)
        account = accounts.setdefault(run["accountId"], _Tally())
        account.add(run)
        if account.last == run["finished"]:
            names[run["accountId"]] = run["accountName"]
        category = _category(run)
        if category == "clean":
            continue
        detail = str(run["detail"] or "").strip()
        key = (run["taskName"], category, _issue_key(detail))
        issue = issues.setdefault(
            key, {"taskName": run["taskName"], "category": category.upper(), "detail": "", "count": 0, "last": None}
        )
        issue["count"] += 1
        if issue["last"] is None or run["finished"] > issue["last"]:
            issue["last"] = run["finished"]
            issue["detail"] = detail

    top = sorted(issues.values(), key=lambda item: (-item["count"], -item["last"]))[:MAX_ISSUES]
    return {
        "ok": True,
        "bucketMinutes": minutes,
        "retentionDays": RETENTION_DAYS,
        "from": _iso(start),
        "to": _iso(end),
        "totals": totals.payload(),
        "timeline": [
            {"start": _iso(first + timedelta(minutes=minutes * i)), **bucket.payload()}
            for i, bucket in enumerate(buckets)
        ],
        "tasks": [
            {"taskName": name, **tally.payload()}
            for name, tally in sorted(tasks.items(), key=lambda item: (-item[1].runs, item[0]))
        ],
        "accounts": [
            {"accountId": account_id, "accountName": names.get(account_id, ""), **tally.payload()}
            for account_id, tally in sorted(accounts.items(), key=lambda item: names.get(item[0], "").lower())
        ],
        "issues": [
            {
                "taskName": item["taskName"],
                "category": item["category"],
                "detail": item["detail"],
                "count": item["count"],
                "lastSeenAt": _iso(_local(item["last"])),
            }
            for item in top
        ],
    }


def history_row(run: dict[str, Any]) -> dict[str, Any]:
    row = {
        "accountId": run["accountId"],
        "accountName": run["accountName"],
        "taskName": run["taskName"],
        "startedAt": _iso(_local(run["started"])),
        "finishedAt": _iso(_local(run["finished"])),
        "outcome": run["outcome"],
        "warningCount": run["warningCount"],
    }
    if run["detail"] is not None:
        row["detail"] = str(run["detail"])
    if run["next"] is not None:
        row["nextRunAt"] = _iso(_local(run["next"]))
    return row


def run_info(run: dict[str, Any]) -> dict[str, Any]:
    return {
        "startedAt": _iso(run["start"]),
        "endedAt": None if run["active"] else _iso(run["end"]),
        "active": run["active"],
        "source": run["source"],
        "appStartedAt": _iso(run["appStartedAt"]) if run["appStartedAt"] else None,
    }


def current_run_stats(config: dict[str, Any], workspace: Path, account_id: str = "", *, running: bool | None = None) -> dict[str, Any]:
    run = current_run(config, workspace, running=running)
    payload = summarize(load_runs(workspace, run["start"], run["end"], account_id), run["start"], run["end"])
    payload["window"] = "run"
    payload["run"] = run_info(run)
    return payload


def current_run_history(
    config: dict[str, Any],
    workspace: Path,
    account_id: str = "",
    *,
    limit: int = 50,
    running: bool | None = None,
) -> dict[str, Any]:
    run = current_run(config, workspace, running=running)
    runs = load_runs(workspace, run["start"], run["end"], account_id)
    return {
        "ok": True,
        "retentionDays": RETENTION_DAYS,
        "runs": [history_row(item) for item in reversed(runs[-limit:])],
    }
