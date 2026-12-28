"""Per-profile Frostguard run activity and debug screenshots (read-only)."""

from __future__ import annotations

import gzip
import io
import os
import re
import sqlite3
import threading
import time
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

_IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_STAMP_RE = re.compile(r"^(?P<stamp>\d{8}T\d{6})(?:\.(?P<ms>\d+))?Z(?:-(?P<label>.*))?$")
_OWNER_RE = re.compile(r"^(?P<name>.+)-(?P<id>\d+)$")
_ACCOUNT_LOG_RE = re.compile(r"^account_.+_(?P<id>\d+)\.log$", re.IGNORECASE)
_SNAPSHOT_REF_RE = re.compile(r"logs[/\\]snapshot[/\\][^\s;,\"')]+?\.(?:png|jpe?g|webp)", re.IGNORECASE)

_SNAPSHOT_TOKEN_RE = re.compile(
    rf"\s*(?:snapshot=)?{_SNAPSHOT_REF_RE.pattern}|\s*snapshot=not-applicable",
    re.IGNORECASE,
)

PREVIEW_WIDTH = 480

_INDEX_TTL = 20.0
_index_lock = threading.Lock()
_index_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_thumb_lock = threading.Lock()
_thumb_cache: OrderedDict[tuple[str, float, int], bytes] = OrderedDict()
_log_count_cache: dict[str, tuple[str, int, int, int]] = {}


# --------------------------------------------------------------------------- activity


def _epoch_ms(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        number = float(value)
        return int(number if number > 1e11 else number * 1000)
    text = str(value).strip()
    if text.isdigit():
        return _epoch_ms(int(text))
    try:
        return int(datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp() * 1000)
    except ValueError:
        return None


def local_iso(ms: int | None) -> str | None:
    if ms is None:
        return None
    try:
        return datetime.fromtimestamp(ms / 1000).isoformat(timespec="seconds")
    except (OverflowError, OSError, ValueError):
        return None


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {str(row[0]) for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def profile_activity(workspace: Path, profile_ids: list[str], *, now: datetime | None = None) -> dict[str, dict[str, Any]]:
    """Today's run counts, last run, and next scheduled run for each profile."""
    from frostguard_workspace import open_db_readonly

    now = now or datetime.now()
    midnight = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    now_ms = int(now.timestamp() * 1000)
    result: dict[str, dict[str, Any]] = {}
    has_history = False

    try:
        conn = open_db_readonly(workspace)
    except (OSError, sqlite3.Error):
        conn = None
    if conn is not None:
        try:
            tables = _tables(conn)
            if "task_run_history" in tables:
                has_history = True
                for row in conn.execute(
                    """
                    SELECT profile_id,
                           COUNT(*),
                           SUM(CASE WHEN outcome = 'FAILED' THEN 1 ELSE 0 END),
                           SUM(CASE WHEN outcome = 'COMPLETED' AND warning_count > 0 THEN 1 ELSE 0 END)
                    FROM task_run_history
                    WHERE finished_at >= ?
                    GROUP BY profile_id
                    """,
                    (midnight,),
                ):
                    result[str(row[0])] = {
                        "runsToday": int(row[1] or 0),
                        "errorsToday": int(row[2] or 0),
                        "warningsToday": int(row[3] or 0),
                    }
                for profile_id in profile_ids:
                    if not profile_id.isdigit():
                        continue
                    last = conn.execute(
                        "SELECT finished_at, task_name FROM task_run_history "
                        "WHERE profile_id = ? ORDER BY finished_at DESC LIMIT 1",
                        (int(profile_id),),
                    ).fetchone()
                    if last:
                        info = result.setdefault(profile_id, {})
                        info["lastRunAt"] = local_iso(_epoch_ms(last[0]))
                        info["lastRunTask"] = str(last[1] or "")
                # Latest recorded schedule for each task that ran in the past day.
                upcoming: dict[str, tuple[int, str]] = {}
                for row in conn.execute(
                    """
                    SELECT profile_id, task_name, next_run_at, MAX(finished_at)
                    FROM task_run_history
                    WHERE finished_at >= ?
                    GROUP BY profile_id, task_name
                    """,
                    (now_ms - 86_400_000,),
                ):
                    due = _epoch_ms(row[2])
                    if due is None:
                        continue
                    key = str(row[0])
                    if key not in upcoming or due < upcoming[key][0]:
                        upcoming[key] = (due, str(row[1] or ""))
                for key, (due, task) in upcoming.items():
                    info = result.setdefault(key, {})
                    info["scheduledRunAt"] = local_iso(due)
                    info["scheduledTask"] = task
            if "daily_task" in tables:
                try:
                    for row in conn.execute("SELECT profile_id, MAX(last_execution) FROM daily_task GROUP BY profile_id"):
                        info = result.setdefault(str(row[0]), {})
                        if not info.get("lastRunAt"):
                            info["lastRunAt"] = local_iso(_epoch_ms(row[1]))
                except sqlite3.Error:
                    pass
        except sqlite3.Error:
            has_history = False
        finally:
            conn.close()

    if not has_history:
        today = now.date().isoformat()
        for profile_id, path in _account_logs(workspace).items():
            errors, warnings = _count_account_log(path, today)
            info = result.setdefault(profile_id, {})
            info["errorsToday"] = errors
            info["warningsToday"] = warnings
            if not info.get("lastRunAt"):
                try:
                    info["lastRunAt"] = local_iso(int(path.stat().st_mtime * 1000))
                except OSError:
                    pass
    for info in result.values():
        info["countSource"] = "runs" if has_history else "logs"
    return result


def _account_logs(workspace: Path) -> dict[str, Path]:
    logs = Path(workspace) / "logs"
    found: dict[str, Path] = {}
    if not logs.is_dir():
        return found
    for path in logs.glob("account_*.log"):
        match = _ACCOUNT_LOG_RE.match(path.name)
        if not match:
            continue
        key = match.group("id")
        try:
            if key not in found or path.stat().st_mtime > found[key].stat().st_mtime:
                found[key] = path
        except OSError:
            continue
    return found


def _count_lines(data: bytes, today: bytes) -> tuple[int, int]:
    errors = warnings = 0
    for line in data.splitlines():
        if not line.startswith(today):
            continue
        level = line[20:28]
        if level.startswith(b"[ERROR]") or level.startswith(b"[FATAL]"):
            errors += 1
        elif level.startswith(b"[WARN"):
            warnings += 1
    return errors, warnings


def _count_account_log(path: Path, today: str) -> tuple[int, int]:
    """Incremental count of today's ERROR and WARN lines in one account log."""
    key = str(path)
    try:
        size = path.stat().st_size
    except OSError:
        return 0, 0
    cached = _log_count_cache.get(key)
    offset, errors, warnings = 0, 0, 0
    if cached and cached[0] == today and cached[1] <= size:
        _, offset, errors, warnings = cached
    if offset < size:
        try:
            with path.open("rb") as handle:
                handle.seek(offset)
                data = handle.read()
        except OSError:
            return errors, warnings
        end = data.rfind(b"\n") + 1
        more_errors, more_warnings = _count_lines(data[:end], today.encode())
        errors += more_errors
        warnings += more_warnings
        offset += end
    _log_count_cache[key] = (today, offset, errors, warnings)
    return errors, warnings


# --------------------------------------------------------------------------- snapshots


def snapshot_ref(text: str) -> str:
    """Path under logs/snapshot referenced by a log line, or empty."""
    match = _SNAPSHOT_REF_RE.search(str(text or ""))
    if not match:
        return ""
    return match.group(0).replace("\\", "/")[len("logs/snapshot/") :]


def strip_snapshot_ref(text: str) -> str:
    cleaned = _SNAPSHOT_TOKEN_RE.sub(" ", str(text or ""))
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    return re.sub(r"[;,]\s*(?=[.;,]|$)", "", cleaned).strip(" ;,")


def snapshot_root(workspace: Path) -> Path:
    return Path(workspace) / "logs" / "snapshot"


def _describe(relative: str, mtime: float) -> dict[str, Any]:
    parts = relative.split("/")
    filename = parts[-1]
    category = parts[0] if len(parts) > 1 else ""
    owner = parts[1] if len(parts) > 2 else ""
    owner_match = _OWNER_RE.match(owner)
    stem = PurePosixPath(filename).stem
    stamp = _STAMP_RE.match(stem)
    captured = datetime.fromtimestamp(mtime, timezone.utc)
    label = stem
    if stamp:
        try:
            captured = datetime.strptime(stamp.group("stamp"), "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
            if stamp.group("ms"):
                captured = captured.replace(microsecond=int(stamp.group("ms")[:6].ljust(6, "0")))
            label = stamp.group("label") or ""
        except ValueError:
            pass
    return {
        "path": relative,
        "category": category,
        "owner": owner,
        "profileId": owner_match.group("id") if owner_match else "",
        "label": label.replace("-", " "),
        "capturedAt": captured.astimezone().replace(tzinfo=None).isoformat(timespec="seconds"),
        "_sort": captured.timestamp(),
    }


def _scan(root: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    stack: list[tuple[str, str]] = [(str(root), "")]
    while stack:
        folder, prefix = stack.pop()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    relative = f"{prefix}{entry.name}"
                    if entry.is_dir(follow_symlinks=False):
                        stack.append((entry.path, f"{relative}/"))
                    elif os.path.splitext(entry.name)[1].lower() in _IMAGE_TYPES and entry.is_file(follow_symlinks=False):
                        mtime = 0.0 if _STAMP_RE.match(entry.name) else entry.stat().st_mtime
                        items.append(_describe(relative, mtime))
        except OSError:
            continue
    items.sort(key=lambda item: item["_sort"], reverse=True)
    return items


def _index(root: Path, *, fresh: bool = False) -> list[dict[str, Any]]:
    key = str(root)
    with _index_lock:
        cached = _index_cache.get(key)
        if cached and not fresh and time.monotonic() - cached[0] < _INDEX_TTL:
            return cached[1]
        items = _scan(root) if root.is_dir() else []
        _index_cache.clear()
        _index_cache[key] = (time.monotonic(), items)
        return items


def _profile_names(workspace: Path) -> dict[str, str]:
    from frostguard_workspace import list_profiles

    try:
        return {str(row.get("id")): str(row.get("name") or "") for row in list_profiles(workspace)}
    except Exception:  # noqa: BLE001
        return {}


def _public(item: dict[str, Any], names: dict[str, str]) -> dict[str, Any]:
    row = {key: value for key, value in item.items() if key != "_sort"}
    row["account"] = names.get(item["profileId"]) or item["owner"] or "Shared"
    return row


def list_snapshots(
    workspace: Path,
    *,
    profile_id: str = "",
    category: str = "",
    query: str = "",
    offset: int = 0,
    limit: int = 48,
    fresh: bool = False,
) -> dict[str, Any]:
    items = _index(snapshot_root(workspace), fresh=fresh)
    names = _profile_names(workspace)
    needle = query.strip().lower()
    categories: dict[str, int] = {}
    matched: list[dict[str, Any]] = []
    for item in items:
        if profile_id and item["profileId"] != profile_id:
            continue
        if needle:
            haystack = f"{item['path']} {item['label']} {names.get(item['profileId'], '')} {item['capturedAt']}".lower()
            if needle not in haystack:
                continue
        categories[item["category"]] = categories.get(item["category"], 0) + 1
        if category and item["category"] != category:
            continue
        matched.append(item)
    start = max(0, offset)
    page = matched[start : start + max(1, min(limit, 120))]
    return {
        "ok": True,
        "total": len(matched),
        "folderTotal": len(items),
        "offset": start,
        "items": [_public(item, names) for item in page],
        "categories": [{"name": name, "count": count} for name, count in sorted(categories.items())],
    }


def resolve_snapshot(workspace: Path, relative: str) -> Path:
    """Resolve a snapshot path, refusing anything outside logs/snapshot."""
    text = str(relative or "").replace("\\", "/").strip()
    if text.lower().startswith("logs/snapshot/"):
        text = text[len("logs/snapshot/") :]
    root = snapshot_root(workspace).resolve()
    if not text or text.startswith("/") or ":" in text or ".." in text.split("/"):
        raise FileNotFoundError("Screenshot not found")
    path = (root / text).resolve()
    if root not in path.parents or path.suffix.lower() not in _IMAGE_TYPES or not path.is_file():
        raise FileNotFoundError("Screenshot not found")
    return path


def snapshot_media_type(path: Path) -> str:
    return _IMAGE_TYPES[path.suffix.lower()]


def snapshot_thumbnail(path: Path, width: int = 240) -> bytes | None:
    try:
        key = (str(path), path.stat().st_mtime, width)
    except OSError:
        return None
    with _thumb_lock:
        cached = _thumb_cache.get(key)
        if cached is not None:
            _thumb_cache.move_to_end(key)
            return cached
    try:
        from PIL import Image

        with Image.open(path) as image:
            image.thumbnail((width, width * 2))
            buffer = io.BytesIO()
            image.convert("RGB").save(buffer, format="JPEG", quality=72)
    except Exception:  # noqa: BLE001
        return None
    data = buffer.getvalue()
    with _thumb_lock:
        _thumb_cache[key] = data
        while len(_thumb_cache) > 400:
            _thumb_cache.popitem(last=False)
    return data


def _find_log_line(path: Path, needle: bytes) -> str:
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rb") as handle:
            data = handle.read()
    except (OSError, EOFError):
        return ""
    index = data.find(needle)
    if index < 0:
        return ""
    start = data.rfind(b"\n", 0, index) + 1
    end = data.find(b"\n", index)
    return data[start : end if end >= 0 else len(data)].decode("utf-8", errors="replace").strip()


def snapshot_detail(workspace: Path, relative: str) -> dict[str, Any]:
    from frostguard_logs import parse_frostguard_log_line

    path = resolve_snapshot(workspace, relative)
    rel = path.relative_to(snapshot_root(workspace).resolve()).as_posix()
    item = _describe(rel, path.stat().st_mtime)
    detail = _public(item, _profile_names(workspace))
    logs = Path(workspace) / "logs"
    needle = f"snapshot/{rel}".encode()
    candidates: list[Path] = []
    if item["profileId"]:
        candidates.extend(logs.glob(f"account_*_{item['profileId']}.log"))
        day = item["capturedAt"][:10]
        rolled = sorted(
            (p for p in logs.glob(f"account_*_{item['profileId']}.*.gz") if p.name.split(".")[-3] >= day),
            key=lambda p: p.name.split(".")[-3],
        )
        candidates.extend(rolled[:2])
    candidates.append(logs / "frostguard.log")
    candidates.extend(sorted((logs / "archive").glob(f"frostguard.{item['capturedAt'][:10]}.*.log.gz")))
    detail["log"] = None
    for candidate in candidates:
        line = _find_log_line(candidate, needle)
        if not line:
            continue
        parsed = parse_frostguard_log_line(line)
        if parsed:
            message = strip_snapshot_ref(str(parsed.get("message") or ""))
            detail["log"] = {"time": parsed.get("time"), "level": parsed.get("level"), "message": message}
            break
    return {"ok": True, **detail}
