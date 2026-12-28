"""Feed Frostguard account logs into shapes compatible with log_reader consumers."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from frostguard_workspace import recent_log_paths, resolve_workspace, tail_log_file

# SLF4J line written to workspace logs/frostguard.log.
_FROSTGUARD_LINE_RE = re.compile(
    r"^(?P<time>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)\s+"
    r"(?P<level>TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL)\s+"
    r"\[[^\]]*\]\s+"
    r"(?P<logger>\S+)\s+-\s+"
    r"(?P<message>.*)$",
    re.IGNORECASE,
)
_TASK_ACCOUNT_RE = re.compile(r"^(?P<account>.+?)\s+-\s+(?P<message>.*)$")
_SENSITIVE_RE = re.compile(r"(token|password|secret|chat[\s_-]?id|api[\s_-]?key)", re.IGNORECASE)
_LONG_NUMBER_RE = re.compile(r"\b\d{6,}\b")

# Best-effort parse of common bot log lines.
_LINE_RE = re.compile(
    r"^(?P<time>\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(?:[.,]\d+)?)\s+"
    r"(?:\[?(?P<level>TRACE|DEBUG|INFO|WARN(?:ING)?|ERROR|FATAL)\]?\s+)?"
    r"(?:\[(?P<account>[^\]]+)\]\s+)?"
    r"(?P<message>.+)$",
    re.IGNORECASE,
)
_ACCOUNT_FROM_NAME = re.compile(r"account[_-]?(?P<id>.+)\.log$", re.IGNORECASE)
_ACCOUNT_PROFILE_FILE_RE = re.compile(r"^account_(?P<name>.+)_(?P<id>\d+)\.log$", re.IGNORECASE)
_ROUTINE_LINE_RE = re.compile(
    r"^(?P<routine>[A-Za-z][\w]*):\s+(?P<profile>.+?)\s+-\s+(?P<body>.*)$"
)
_ATTEMPT_RE = re.compile(r"attempt(?:=|\s+)(\d+)\s*/\s*(\d+)", re.IGNORECASE)
# Startup waits, OCR guesses, and schedule notes. They are not the failure.
_TRANSIENT_WARN_RE = re.compile(
    r"home screen not found|"
    r"waiting \d+ seconds|"
    r"ocr failed|"
    r"char mismatch|"
    r"outside valid window|"
    r"unsupported startup screen|"
    r"task rescheduled to retry",
    re.IGNORECASE,
)
_ACTIONABLE_WARN_RE = re.compile(
    r"did not complete|did not open|could not|not detected|not confirmed|"
    r"\bfailed\b|failure=|not found",
    re.IGNORECASE,
)


def _account_from_path(path: Path) -> str:
    match = _ACCOUNT_FROM_NAME.search(path.name)
    if match:
        return match.group("id").strip() or path.stem
    return path.stem


def _display_time(raw: str) -> str:
    text = str(raw or "").strip()
    if "T" in text:
        clock = text.split("T", 1)[1]
        clock = clock.split("+", 1)[0].split("-", 1)[0].split("Z", 1)[0]
        clock = clock.split(".", 1)[0]
        return f"{text[:10]} {clock}"
    return text


def _logger_name(logger: str) -> str:
    parts = [part for part in str(logger or "").split(".") if part]
    return parts[-1] if parts else ""


def _safe_message(message: str) -> str:
    text = str(message or "")
    if not _SENSITIVE_RE.search(text):
        return text
    return _LONG_NUMBER_RE.sub("…", text)


def parse_frostguard_runtime_line(line: str, *, log_file: str = "frostguard.log") -> dict[str, Any] | None:
    text = (line or "").rstrip("\r\n")
    match = _FROSTGUARD_LINE_RE.match(text.strip())
    if not match:
        return None
    level = (match.group("level") or "INFO").upper()
    if level == "WARNING":
        level = "WARN"
    logger = _logger_name(match.group("logger"))
    message = (match.group("message") or "").strip()
    account = ""
    if logger == "TaskQueue":
        named = _TASK_ACCOUNT_RE.match(message)
        if named:
            account = named.group("account").strip()
            message = named.group("message").strip()
    if logger and logger != "TaskQueue":
        message = f"{logger}: {message}" if message else logger
    message = _safe_message(message)
    if not account:
        account = "Frostguard"
    return {
        "time": _display_time(match.group("time")),
        "level": level,
        "account": account,
        "name": account,
        "message": message,
        "alertable": level in {"WARN", "ERROR", "FATAL"},
        "source": "frostguard",
        "logFile": log_file,
        "raw": text,
    }


def parse_frostguard_log_line(line: str, *, default_account: str = "") -> dict[str, Any] | None:
    runtime = parse_frostguard_runtime_line(line)
    if runtime:
        if default_account and not runtime.get("account"):
            runtime["account"] = default_account
            runtime["name"] = default_account
        return runtime
    text = (line or "").rstrip("\r\n")
    if not text.strip():
        return None
    match = _LINE_RE.match(text.strip())
    if match:
        level = (match.group("level") or "INFO").upper()
        if level == "WARNING":
            level = "WARN"
        account = (match.group("account") or default_account or "").strip()
        return {
            "time": match.group("time"),
            "level": level,
            "account": account,
            "message": _safe_message((match.group("message") or "").strip()),
            "alertable": level in {"WARN", "ERROR", "FATAL"},
            "source": "frostguard",
            "raw": text,
        }
    return {
        "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S"),
        "level": "INFO",
        "account": default_account,
        "message": text.strip(),
        "alertable": False,
        "source": "frostguard",
        "raw": text,
    }


def _profile_from_account_log(path: Path) -> str:
    match = _ACCOUNT_PROFILE_FILE_RE.match(path.name)
    if not match:
        return ""
    return match.group("name").replace("_", " ").strip()


def frostguard_profile_name(message: str, *, fallback: str = "") -> str:
    match = _ROUTINE_LINE_RE.match(str(message or "").strip())
    if match:
        profile = match.group("profile").strip()
        if profile:
            return profile
    return (fallback or "").strip() or "Frostguard"


def frostguard_alert_text(message: str) -> str:
    text = str(message or "").strip()
    match = _ROUTINE_LINE_RE.match(text)
    body = match.group("body").strip() if match else text
    if " | " in body:
        body = body.rsplit(" | ", 1)[-1].strip()
    return body or text


def frostguard_push_category(level: str, message: str) -> str | None:
    """Category for a Frostguard line that should push, or None to stay quiet.

    Errors push. Warnings push only when the routine actually failed. Intermediate
    retries, OCR misses, and "still waiting for home" lines do not, so they cannot
    occupy the warning slot and hide a later failure.
    """
    normalized = str(level or "").upper()
    if normalized == "FATAL":
        normalized = "ERROR"
    if normalized not in {"ERROR", "WARN"}:
        return None
    text = str(message or "").strip()
    if not text:
        return None
    if normalized == "WARN":
        attempt = _ATTEMPT_RE.search(text)
        if attempt and int(attempt.group(1)) < int(attempt.group(2)):
            return None
        if _TRANSIENT_WARN_RE.search(text):
            return None
        if not _ACTIONABLE_WARN_RE.search(text):
            return None
    match = _ROUTINE_LINE_RE.match(text)
    routine = match.group("routine") if match else "Frostguard"
    if routine.lower().endswith("routine"):
        routine = routine[: -len("routine")]
    slug = re.sub(r"[^a-z0-9]+", "", routine.lower()) or "frostguard"
    kind = "error" if normalized == "ERROR" else "warning"
    return f"{slug}:{kind}"


def frostguard_push_row(
    parsed: dict[str, Any],
    *,
    fallback_name: str = "",
    raw_line: str = "",
) -> dict[str, str] | None:
    from frostguard_activity import snapshot_ref, strip_snapshot_ref

    level = str(parsed.get("level") or "").upper()
    if level == "FATAL":
        level = "ERROR"
    message = str(parsed.get("message") or "")
    category = frostguard_push_category(level, message)
    if not category:
        return None
    name = frostguard_profile_name(
        message,
        fallback=fallback_name or str(parsed.get("name") or parsed.get("account") or ""),
    )
    text = frostguard_alert_text(message)
    row = {
        "time": str(parsed.get("time") or ""),
        "level": level,
        "account": name,
        "name": name,
        "message": (strip_snapshot_ref(text) or text) if "snapshot" in text.lower() else text,
        "source": "frostguard",
        "category": category,
    }
    snapshot = snapshot_ref(raw_line) or snapshot_ref(message)
    if snapshot:
        row["snapshot"] = snapshot
    return row


def _tail_lines(path: Path, *, max_lines: int) -> list[str]:
    """Last lines of a log without reading the whole file into memory."""
    if max_lines <= 0 or not path.is_file():
        return []
    try:
        size = path.stat().st_size
        read_bytes = min(size, max(8192, max_lines * 480))
        with path.open("rb") as handle:
            if size > read_bytes:
                handle.seek(size - read_bytes)
            data = handle.read().decode("utf-8", errors="replace")
    except OSError:
        return []
    lines = data.splitlines()
    if size > read_bytes and lines:
        lines = lines[1:]
    return lines[-max_lines:]


def collect_frostguard_push_rows(
    config: dict[str, Any],
    *,
    max_files: int = 8,
    max_lines: int = 120,
) -> list[dict[str, str]]:
    """Newest actionable Frostguard warnings and errors, oldest first."""
    workspace = resolve_workspace(config)
    rows: list[dict[str, str]] = []
    runtime = _runtime_log_path(workspace)
    for line in _tail_lines(runtime, max_lines=max_lines):
        parsed = parse_frostguard_runtime_line(line, log_file=runtime.name)
        if not parsed:
            continue
        row = frostguard_push_row(parsed, raw_line=line)
        if row:
            rows.append(row)
    for path in recent_log_paths(workspace, limit=max_files):
        fallback = _profile_from_account_log(path)
        for line in _tail_lines(path, max_lines=max_lines):
            parsed = parse_frostguard_log_line(line, default_account=fallback)
            if not parsed:
                continue
            row = frostguard_push_row(parsed, fallback_name=fallback, raw_line=line)
            if row:
                rows.append(row)
    rows.sort(key=lambda row: str(row.get("time") or ""))
    return rows


def _runtime_log_path(workspace: Path) -> Path:
    return Path(workspace) / "logs" / "frostguard.log"


_SLOT_GOT_RE = re.compile(
    r"\[TaskQueue-(?P<profile>[^\]]+)\].*\bgot slot dev (?P<dev>\d+)\b",
    re.IGNORECASE,
)
_SLOT_RELEASED_RE = re.compile(
    r"\[TaskQueue-(?P<profile>[^\]]+)\].*\breleased dev (?P<dev>\d+)\b",
    re.IGNORECASE,
)
_APP_START_RE = re.compile(r"Initializing Frostguard with workspace\b", re.IGNORECASE)
_QUEUE_STOPPED_RE = re.compile(
    r"-\s+(?P<profile>.+?)\s+-\s+TaskQueue stopped\b",
    re.IGNORECASE,
)
_ALL_QUEUES_STOPPED_RE = re.compile(
    r"queue worker\(s\) terminated|Analytics event sent: bot_stopped",
    re.IGNORECASE,
)


def account_log_mtime(workspace: Path, profile_id: str) -> float:
    """Newest account log for this profile. Zero when the profile has no log."""
    logs = Path(workspace) / "logs"
    if not profile_id or not logs.is_dir():
        return 0.0
    newest = 0.0
    for path in logs.glob(f"account_*_{profile_id}.log"):
        try:
            newest = max(newest, path.stat().st_mtime)
        except OSError:
            continue
    return newest


def active_emulator_holders(path: Path) -> dict[int, str]:
    """Emulator number to the profile that currently holds that slot.

    Several profiles share one emulator number. Frostguard logs
    ``got slot dev N`` when a profile takes the screen and ``released dev N``
    when it gives the screen up. The others are waiting, not on screen.
    """
    holders: dict[int, str] = {}
    if not path.is_file():
        return holders
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return holders
    start = 0
    for index, line in enumerate(lines):
        if _APP_START_RE.search(line):
            start = index
    for line in lines[start:]:
        if _ALL_QUEUES_STOPPED_RE.search(line):
            holders.clear()
            continue
        stopped = _QUEUE_STOPPED_RE.search(line)
        if stopped:
            name = stopped.group("profile").strip().casefold()
            for dev, holder in list(holders.items()):
                if holder.casefold() == name:
                    del holders[dev]
            continue
        released = _SLOT_RELEASED_RE.search(line)
        if released:
            dev = int(released.group("dev"))
            if holders.get(dev, "").casefold() == released.group("profile").strip().casefold():
                del holders[dev]
            continue
        got = _SLOT_GOT_RE.search(line)
        if got:
            holders[int(got.group("dev"))] = got.group("profile").strip()
    return holders


def task_queue_running_in_log(path: Path) -> bool:
    """True when Start Bot's task queue is still working.

    The Frostguard window stays open, and its bridge answers, while Start Bot
    has not been pressed. Queue threads log ``[TaskQueue-…]`` while automation
    is running and ``TaskQueue stopped`` when it ends. The latest of those wins.
    """
    if not path.is_file():
        return False
    running = False
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if "TaskQueue stopped" in line:
                    running = False
                elif "[TaskQueue-" in line:
                    running = True
    except OSError:
        return False
    return running


def frostguard_task_queue_running(config: dict[str, Any]) -> bool:
    workspace = resolve_workspace(config)
    return task_queue_running_in_log(_runtime_log_path(workspace))


def _scan_runtime_issues(path: Path, *, limit: int = 200) -> tuple[int, int, list[dict[str, Any]]]:
    """Count today's warnings and errors, and keep the newest issue lines."""
    if not path.is_file():
        return 0, 0, []
    today = datetime.now().astimezone().date().isoformat()
    errors = 0
    warnings = 0
    issues: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if not line.startswith(today):
                    continue
                parsed = parse_frostguard_runtime_line(line, log_file=path.name)
                if not parsed:
                    continue
                level = parsed["level"]
                if level == "ERROR" or level == "FATAL":
                    errors += 1
                elif level == "WARN":
                    warnings += 1
                else:
                    continue
                issues.append(parsed)
                if len(issues) > limit:
                    del issues[: len(issues) - limit]
    except OSError:
        return 0, 0, []
    issues.reverse()
    return errors, warnings, issues


def collect_frostguard_log_entries(
    config: dict[str, Any],
    *,
    max_files: int = 8,
    max_lines_per_file: int = 80,
    recent_limit: int = 200,
) -> dict[str, Any]:
    """Return dashboard logs from the Frostguard workspace, not GnBots files."""
    workspace = resolve_workspace(config)
    entries: list[dict[str, Any]] = []
    runtime = _runtime_log_path(workspace)
    if runtime.is_file():
        for line in tail_log_file(runtime, max_lines=max(recent_limit, max_lines_per_file)):
            parsed = parse_frostguard_runtime_line(line, log_file=runtime.name)
            if parsed:
                entries.append(parsed)
    for path in recent_log_paths(workspace, limit=max_files):
        account = _account_from_path(path).replace("_", " ")
        for line in tail_log_file(path, max_lines=max_lines_per_file):
            stripped = line.strip()
            if not stripped:
                continue
            parsed = parse_frostguard_runtime_line(stripped, log_file=path.name)
            if parsed is None and _LINE_RE.match(stripped):
                parsed = parse_frostguard_log_line(stripped, default_account=account)
                if parsed:
                    parsed["logFile"] = path.name
            if parsed:
                entries.append(parsed)

    entries.sort(key=lambda row: str(row.get("time") or ""))
    entries.reverse()
    recent = entries[: max(0, int(recent_limit))]
    error_count, warning_count, issues = _scan_runtime_issues(runtime, limit=max(0, int(recent_limit)))
    if not issues:
        issues = [row for row in recent if str(row.get("level") or "").upper() in {"WARN", "ERROR", "FATAL"}]
    errors = issues
    segments = ["frostguard.log"] if runtime.is_file() else []
    return {
        "logs": recent,
        "errorLog": errors,
        "logStats": {
            "errors": error_count,
            "warnings": warning_count,
            "logFile": "frostguard.log" if runtime.is_file() else None,
            "logSegments": segments,
            "clearedAt": None,
        },
    }


def frostguard_log_paths_for_reader(config: dict[str, Any], *, limit: int = 20) -> list[Path]:
    """Paths that log_reader-style helpers can tail."""
    return recent_log_paths(resolve_workspace(config), limit=limit)
