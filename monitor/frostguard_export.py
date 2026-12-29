"""Zip export of Frostguard logs and debug screenshots for a time range."""

from __future__ import annotations

import csv
import io
import json
import queue
import re
import sqlite3
import threading
import time
import zipfile
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from frostguard_activity import _SNAPSHOT_REF_RE, _index, snapshot_root
from frostguard_runs import history_row, load_runs, read_log_bytes, runtime_log_files

_ACCOUNT_RE = re.compile(r"^account_(?P<name>.+)_(?P<id>\d+)(?:\.(?P<day>\d{4}-\d{2}-\d{2})\.(?P<index>\d+)\.gz|\.log)$")
_ANY_STAMP_RE = re.compile(
    rb"^(?:(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2})|Session Started: (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}))",
    re.MULTILINE,
)
_ISSUE_RE = re.compile(rb"\d{4}-\d{2}-\d{2}[ T]\S+[ \t]+\[?(?:WARN|ERROR|FATAL)")
_SECRET_RE = re.compile(rb":[A-Za-z0-9_-]{30,}")
_SNAPSHOT_BYTES_RE = re.compile(_SNAPSHOT_REF_RE.pattern.encode(), re.IGNORECASE)
_CHUNK = 256 * 1024

_preview_lock = threading.Lock()
_preview_cache: dict[tuple[Any, ...], tuple[float, dict[str, Any]]] = {}


def _stamp(value: datetime) -> bytes:
    return value.strftime("%Y-%m-%d %H:%M:%S").encode()


def _next_stamp(data: bytes, offset: int) -> tuple[int, bytes] | None:
    match = _ANY_STAMP_RE.search(data, offset)
    if not match:
        return None
    raw = match.group(1) or match.group(2)
    return match.start(), raw[:10] + b" " + raw[11:19]


def _seek(data: bytes, target: bytes) -> int:
    """Offset of the first timestamped line at or after ``target``."""
    low, high = 0, len(data)
    while high - low > 64 * 1024:
        middle = (low + high) // 2
        found = _next_stamp(data, middle)
        if found is None or found[1] >= target:
            high = middle
        else:
            low = found[0] + 1
    offset = low
    while True:
        found = _next_stamp(data, offset)
        if found is None:
            return len(data)
        if found[1] >= target:
            return found[0]
        offset = found[0] + 1


def slice_log(data: bytes, start: datetime, end: datetime) -> bytes:
    """Lines of a log whose timestamps fall inside the range, with their continuation lines."""
    begin = _seek(data, _stamp(start))
    if begin >= len(data):
        return b""
    finish = _seek(data, _stamp(end + timedelta(seconds=1)))
    if finish <= begin:
        return b""
    if data.startswith(b"Session Started: ", begin):
        previous = data.rfind(b"\n", 0, max(0, begin - 1)) + 1
        if data.startswith(b"-----", previous):
            begin = previous
    if finish < len(data) and data.startswith(b"Session Started: ", finish):
        previous = data.rfind(b"\n", begin, max(begin, finish - 1)) + 1
        if previous > begin and data.startswith(b"-----", previous):
            finish = previous
    return _redact(data[begin:finish])


def _redact(data: bytes) -> bytes:
    """Mask Telegram bot tokens (``<id>:<secret>``)."""
    pieces: list[bytes] = []
    done = 0
    for match in _SECRET_RE.finditer(data):
        colon = match.start()
        begin = colon
        while begin > done and colon - begin < 12 and 48 <= data[begin - 1] <= 57:
            begin -= 1
        if colon - begin < 8:
            continue
        pieces.append(data[done:begin])
        pieces.append(b"[redacted]")
        done = match.end()
    if not pieces:
        return data
    pieces.append(data[done:])
    return b"".join(pieces)


def _log_sources(workspace: Path, start: datetime, account_id: str) -> list[tuple[str, list[Path]]]:
    logs = Path(workspace) / "logs"
    oldest = start.date().isoformat()
    accounts: dict[str, list[tuple[str, int, Path]]] = {}
    if logs.is_dir():
        for path in logs.glob("account_*"):
            match = _ACCOUNT_RE.match(path.name)
            if not match or (account_id and match.group("id") != account_id):
                continue
            day = match.group("day")
            if day and day < oldest:
                continue
            name = f"account_{match.group('name')}_{match.group('id')}.log"
            order = (day, int(match.group("index")), path) if day else ("9999", 0, path)
            accounts.setdefault(name, []).append(order)
    sources = [(name, [path for *_, path in sorted(rows)]) for name, rows in sorted(accounts.items())]
    if not account_id:
        runtime = [path for path, day in runtime_log_files(workspace) if not day or day >= oldest]
        if runtime:
            sources.insert(0, ("frostguard.log", runtime))
    return sources


def _log_parts(paths: list[Path], start: datetime, end: datetime) -> Iterator[bytes]:
    floor = start.timestamp()
    for path in paths:
        try:
            if path.stat().st_mtime < floor:
                continue
        except OSError:
            continue
        part = slice_log(read_log_bytes(path), start, end)
        if part:
            yield part if part.endswith(b"\n") else part + b"\n"


def _issue_refs(data: bytes) -> set[str]:
    refs: set[str] = set()
    index = data.find(b"logs")
    while index >= 0:
        if data[index + 5 : index + 13] == b"snapshot":
            match = _SNAPSHOT_BYTES_RE.match(data, index)
            if match:
                begin = data.rfind(b"\n", 0, index) + 1
                if _ISSUE_RE.match(data, begin):
                    ref = match.group(0).decode("utf-8", errors="replace").replace("\\", "/")
                    refs.add(ref[len("logs/snapshot/") :])
        index = data.find(b"logs", index + 4)
    return refs


def _screenshots(workspace: Path, start: datetime, end: datetime, account_id: str) -> list[tuple[str, Path, int]]:
    root = snapshot_root(workspace)
    low, high = start.timestamp(), end.timestamp() + 1
    found: list[tuple[str, Path, int]] = []
    for item in _index(root):
        if item["_sort"] < low:
            break
        if item["_sort"] > high or (account_id and item["profileId"] != account_id):
            continue
        path = root / item["path"]
        try:
            found.append((item["path"], path, path.stat().st_size))
        except OSError:
            continue
    found.reverse()
    return found


def _runs(workspace: Path, start: datetime, end: datetime, account_id: str) -> list[dict[str, Any]]:
    try:
        return load_runs(workspace, start, end, account_id)
    except (LookupError, OSError, sqlite3.Error):
        return []


def _is_issue(relative: str, refs: set[str]) -> bool:
    return relative in refs or relative.startswith(("warnings/", "errors/"))


def _run_issue_refs(runs: list[dict[str, Any]]) -> set[str]:
    refs: set[str] = set()
    for run in runs:
        if run["outcome"] == "COMPLETED" and run["warningCount"] <= 0:
            continue
        for match in _SNAPSHOT_REF_RE.finditer(str(run["detail"] or "")):
            refs.add(match.group(0).replace("\\", "/")[len("logs/snapshot/") :])
    return refs


def preview_export(workspace: Path, start: datetime, end: datetime, account_id: str = "") -> dict[str, Any]:
    key = (str(workspace), _stamp(start), account_id, int(end.timestamp() // 60))
    with _preview_lock:
        cached = _preview_cache.get(key)
    if cached and time.monotonic() - cached[0] < 60:
        return cached[1]
    log_files = log_bytes = 0
    refs = _run_issue_refs(_runs(workspace, start, end, account_id))
    for _, paths in _log_sources(workspace, start, account_id):
        size = 0
        for part in _log_parts(paths, start, end):
            size += len(part)
            refs |= _issue_refs(part)
        if size:
            log_files += 1
            log_bytes += size
    shots = _screenshots(workspace, start, end, account_id)
    issues = [shot for shot in shots if _is_issue(shot[0], refs)]
    result = {
        "ok": True,
        "from": start.isoformat(timespec="seconds"),
        "to": end.isoformat(timespec="seconds"),
        "logFiles": log_files,
        "logBytes": log_bytes,
        "screenshots": len(shots),
        "screenshotBytes": sum(shot[2] for shot in shots),
        "issueScreenshots": len(issues),
        "issueScreenshotBytes": sum(shot[2] for shot in issues),
    }
    with _preview_lock:
        _preview_cache.clear()
        _preview_cache[key] = (time.monotonic(), result)
    return result


class _Sink(io.RawIOBase):
    def __init__(self, out: queue.Queue[bytes | BaseException | None], cancelled: threading.Event) -> None:
        self.out = out
        self.cancelled = cancelled
        self.buffer = bytearray()
        self.offset = 0

    def writable(self) -> bool:
        return True

    def write(self, data: Any) -> int:
        self.buffer += data
        self.offset += len(data)
        if len(self.buffer) >= _CHUNK:
            self.flush()
        return len(data)

    def tell(self) -> int:
        return self.offset

    def flush(self) -> None:
        if not self.buffer:
            return
        chunk = bytes(self.buffer)
        self.buffer.clear()
        _put(self.out, chunk, self.cancelled)


def _put(out: queue.Queue[Any], item: Any, cancelled: threading.Event) -> None:
    while not cancelled.is_set():
        try:
            out.put(item, timeout=0.5)
            return
        except queue.Full:
            continue
    raise BrokenPipeError("Export download was cancelled")


def _runs_csv(runs: list[dict[str, Any]]) -> str:
    buffer = io.StringIO()
    fields = ["finishedAt", "startedAt", "accountName", "accountId", "taskName", "outcome", "warningCount", "detail", "nextRunAt"]
    writer = csv.DictWriter(buffer, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for run in runs:
        row = history_row(run)
        for field in ("accountName", "taskName", "detail"):
            value = str(row.get(field) or "")
            if value[:1] in ("=", "+", "-", "@"):
                row[field] = "'" + value
        writer.writerow(row)
    return buffer.getvalue()


def _write_zip(
    sink: _Sink,
    workspace: Path,
    start: datetime,
    end: datetime,
    account_id: str,
    *,
    include_logs: bool,
    screenshots: str,
    window: str,
) -> None:
    runs = _runs(workspace, start, end, account_id)
    refs = _run_issue_refs(runs)
    log_count = shot_count = 0
    with zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as archive:
        if include_logs or screenshots == "issues":
            for name, paths in _log_sources(workspace, start, account_id):
                entry = None
                try:
                    for part in _log_parts(paths, start, end):
                        if screenshots == "issues":
                            refs |= _issue_refs(part)
                        if include_logs:
                            if entry is None:
                                info = zipfile.ZipInfo(f"logs/{name}", time.localtime()[:6])
                                info.compress_type = zipfile.ZIP_DEFLATED
                                entry = archive.open(info, "w", force_zip64=True)
                            entry.write(part)
                finally:
                    if entry is not None:
                        entry.close()
                        log_count += 1
        if include_logs and runs:
            archive.writestr("task-runs.csv", _runs_csv(runs))
        if screenshots != "none":
            for relative, path, _ in _screenshots(workspace, start, end, account_id):
                if screenshots == "issues" and not _is_issue(relative, refs):
                    continue
                try:
                    archive.write(path, f"screenshots/{relative}", compress_type=zipfile.ZIP_STORED)
                    shot_count += 1
                except FileNotFoundError:
                    continue
        summary = {
            "range": window,
            "from": start.isoformat(timespec="seconds"),
            "to": end.isoformat(timespec="seconds"),
            "accountId": account_id or "all",
            "logFiles": log_count,
            "screenshots": shot_count,
            "screenshotFilter": screenshots,
            "exportedAt": datetime.now().isoformat(timespec="seconds"),
        }
        archive.writestr("export.json", json.dumps(summary, indent=2))
    sink.flush()


def stream_export(
    workspace: Path,
    start: datetime,
    end: datetime,
    account_id: str = "",
    *,
    include_logs: bool = True,
    screenshots: str = "issues",
    window: str = "24h",
    cancelled: threading.Event | None = None,
) -> Iterator[bytes]:
    out: queue.Queue[bytes | BaseException | None] = queue.Queue(maxsize=16)
    cancelled = cancelled or threading.Event()

    def worker() -> None:
        try:
            _write_zip(
                _Sink(out, cancelled),
                workspace,
                start,
                end,
                account_id,
                include_logs=include_logs,
                screenshots=screenshots,
                window=window,
            )
            _put(out, None, cancelled)
        except BrokenPipeError:
            pass
        except BaseException as exc:  # noqa: BLE001
            try:
                _put(out, exc, cancelled)
            except BrokenPipeError:
                pass

    threading.Thread(target=worker, name="frostguard-export", daemon=True).start()
    try:
        while not cancelled.is_set():
            try:
                item = out.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                return
            if isinstance(item, BaseException):
                raise item
            yield item
    finally:
        cancelled.set()
