import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frostguard_logs import collect_frostguard_push_rows, frostguard_push_category
from push_notifications import diff_monitor_events


CHIEF_ERROR = (
    "2026-11-18 00:16:07 [ERROR] ChiefOrderRoutine: MainA - "
    "task=Chief Order: Double Time | ChiefOrderRoutine | Chief Order Enact button not detected"
)
CHIEF_WARN = (
    "2026-11-18 00:16:07 [WARN] ChiefOrderRoutine: MainA - "
    "task=Chief Order: Double Time | ChiefOrderRoutine | Routine pass did not complete: Failed to enact order"
)
RESEARCH_RETRY = (
    "2026-11-18 00:16:35 [WARN] ResearchRoutine: MainA - task=Research | "
    "ResearchRoutine | Research tree title was not detected on attempt 1/2."
)
RESEARCH_FINAL = (
    "2026-11-18 00:16:50 [WARN] ResearchRoutine: MainA - task=Research | "
    "ResearchRoutine | Research tree did not open after 2 attempts. Planning next run in 5 minutes."
)
HOME_WAIT = (
    "2026-11-03 23:42:26 [WARN] InitializeRoutine: MainA - "
    "Home screen not found on an unsupported startup screen. Waiting 5 seconds for a passive state change before retrying..."
)
OCR_MISS = "2026-11-03 23:42:59 [WARN] CharacterSwitchHelper: ID configured but OCR failed"
CHAR_MISMATCH = "2026-11-03 23:42:59 [WARN] CharacterSwitchHelper: Char mismatch"
SWITCH_FAILED = (
    "2026-11-03 23:43:01 [ERROR] InitializeRoutine: MainA - "
    "Character switching failed. Character not found. Continuing to next profile."
)


def test_early_capture_attempt_does_not_push():
    message = (
        "InitializeRoutine: Lil Mike - Startup screen capture failed; emulator=18; "
        "captureAttempt=1/3; lastVerifiedState=reconnect"
    )
    assert frostguard_push_category("WARN", message) is None


def test_transient_frostguard_warnings_do_not_push():
    assert frostguard_push_category("WARN", HOME_WAIT.split("] ", 1)[1]) is None
    assert frostguard_push_category("WARN", "CharacterSwitchHelper: ID configured but OCR failed") is None
    assert frostguard_push_category("WARN", "CharacterSwitchHelper: Char mismatch") is None
    assert frostguard_push_category("WARN", RESEARCH_RETRY.split("] ", 1)[1]) is None


def test_failed_routines_push_and_keep_the_profile(tmp_path: Path):
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "account_MainA_21.log").write_text(
        "\n".join(
            [
                HOME_WAIT,
                OCR_MISS,
                CHAR_MISMATCH,
                SWITCH_FAILED,
                CHIEF_ERROR,
                CHIEF_WARN,
                RESEARCH_RETRY,
                RESEARCH_FINAL,
            ]
        ),
        encoding="utf-8",
    )
    rows = collect_frostguard_push_rows(
        {"frostguard_channel": "stable", "frostguard_workspace": str(tmp_path)},
        max_files=4,
        max_lines=40,
    )
    messages = [row["message"] for row in rows]
    assert "Home screen not found" not in " ".join(messages)
    assert any(row["name"] == "MainA" and row["level"] == "ERROR" and "Enact button" in row["message"] for row in rows)
    assert any(row["level"] == "WARN" and "did not complete" in row["message"] for row in rows)
    assert any("did not open" in row["message"] for row in rows)
    assert any("Character switching failed" in row["message"] for row in rows)
    assert all(row["source"] == "frostguard" and row["category"] for row in rows)


def test_diff_notifies_frostguard_error_and_warning():
    events = diff_monitor_events(
        {"latestErrorKey": "", "accountAlerts": {}},
        {
            "latestErrorKey": "MainA|ERROR|chieforder:error",
            "latestErrorMessage": "Chief Order Enact button not detected",
            "latestErrorSource": "frostguard",
            "accountAlerts": {
                "MainA": {
                    "key": "MainA|WARN|research:warning",
                    "name": "MainA",
                    "level": "WARN",
                    "message": "Research tree did not open after 2 attempts. Planning next run in 5 minutes.",
                    "source": "frostguard",
                }
            },
        },
    )
    titles = [event["title"] for event in events]
    assert "Frostguard error" in titles
    assert "Frostguard warning: MainA" in titles
    assert any("Enact button" in event["body"] for event in events)
    assert any("did not open" in event["body"] for event in events)


def test_same_frostguard_alert_does_not_repeat():
    current = {
        "latestErrorKey": "MainA|ERROR|chieforder:error",
        "latestErrorMessage": "Chief Order Enact button not detected",
        "latestErrorSource": "frostguard",
        "accountAlerts": {
            "MainA": {
                "key": "MainA|WARN|research:warning",
                "name": "MainA",
                "level": "WARN",
                "message": "Research tree did not open after 2 attempts.",
                "source": "frostguard",
            }
        },
    }
    assert diff_monitor_events(current, current) == []

def test_frostguard_alert_carries_its_screenshot(tmp_path: Path):
    logs = tmp_path / "logs"
    logs.mkdir()
    shot = "warnings/maina-21/20261118T071607.123Z-warning.png"
    (logs / "account_MainA_21.log").write_text(
        f"{CHIEF_ERROR}; snapshot=logs/snapshot/{shot}.\n"
        f"{CHIEF_WARN}; snapshot=not-applicable\n",
        encoding="utf-8",
    )
    rows = collect_frostguard_push_rows(
        {"frostguard_channel": "stable", "frostguard_workspace": str(tmp_path)},
        max_files=4,
        max_lines=40,
    )
    error = next(row for row in rows if row["level"] == "ERROR")
    warning = next(row for row in rows if row["level"] == "WARN")
    assert error["snapshot"] == shot
    assert error["message"] == "Chief Order Enact button not detected."
    assert "snapshot" not in warning
    assert "snapshot=" not in warning["message"]


def test_push_includes_screenshot_and_viewer_link(monkeypatch):
    import json
    from urllib.parse import parse_qs, urlsplit

    import push_notifications as push

    events = diff_monitor_events(
        {"latestErrorKey": "", "accountAlerts": {}},
        {
            "latestErrorKey": "MainA|ERROR|chieforder:error",
            "latestErrorMessage": "Enact button not detected",
            "latestErrorSource": "frostguard",
            "latestErrorSnapshot": "errors/maina-21/a.png",
            "accountAlerts": {
                "MainA": {
                    "key": "MainA|WARN|research:warning",
                    "name": "MainA",
                    "level": "WARN",
                    "message": "Research tree did not open",
                    "source": "frostguard",
                    "snapshot": "warnings/maina-21/b.png",
                }
            },
        },
    )
    assert {event["snapshot"] for event in events} == {"errors/maina-21/a.png", "warnings/maina-21/b.png"}

    sent = []
    monkeypatch.setattr(push, "ensure_vapid_keys", lambda: {"contact": "mailto:test@example.com"})
    monkeypatch.setattr(push, "_load_vapid", lambda keys: object())
    monkeypatch.setattr(push, "list_subscriptions", lambda: [{"endpoint": "https://push.example/1"}])
    monkeypatch.setattr("pywebpush.webpush", lambda **kwargs: sent.append(json.loads(kwargs["data"])))

    push.send_push_notification("Frostguard error", "body", snapshot="errors/maina-21/a.png")
    push.send_push_notification("Bot started", "body")

    with_shot, plain = sent
    assert with_shot["snapshot"] == "errors/maina-21/a.png"
    image = urlsplit(with_shot["image"])
    assert image.path == "/api/frostguard/snapshots/image"
    assert parse_qs(image.query) == {"path": ["errors/maina-21/a.png"], "preview": ["true"]}
    assert parse_qs(urlsplit(with_shot["url"]).query) == {"snapshot": ["errors/maina-21/a.png"]}
    assert "image" not in plain and plain["url"] == "/"


def test_missing_screenshot_is_not_attached(tmp_path: Path):
    from PIL import Image

    from push_notifications import _available_snapshot

    config = {"frostguard_channel": "stable", "frostguard_workspace": str(tmp_path)}
    folder = tmp_path / "logs" / "snapshot" / "warnings" / "maina-21"
    folder.mkdir(parents=True)
    Image.new("RGB", (720, 1280)).save(folder / "a.png")
    assert _available_snapshot(config, "warnings/maina-21/a.png") == "warnings/maina-21/a.png"
    assert _available_snapshot(config, "warnings/maina-21/gone.png") == ""
