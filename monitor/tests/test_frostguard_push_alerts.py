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
