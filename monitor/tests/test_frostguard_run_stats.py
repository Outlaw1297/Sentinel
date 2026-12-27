import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from frostguard_dashboard import _attach_profile_tasks, _profile_task_label


def test_status_payload_names_the_running_task():
    accounts = [{"id": "21", "name": "MainA", "inSession": True, "runtime": {}}]
    probe = {
        "ok": True,
        "data": {
            "accounts": [
                {
                    "id": 21,
                    "queueActive": True,
                    "queuedCount": 3,
                    "executing": [{"taskName": "Intel", "executing": True}],
                    "nextTask": {"taskName": "Gather", "nextExecutionTime": "2026-12-26T10:00:00"},
                }
            ]
        },
    }
    with patch("frostguard_bridge.uses_native_api", return_value=True):
        with patch("frostguard_bridge.native_api_get", return_value=probe):
            _attach_profile_tasks({"frostguard_channel": "nightly_dev"}, Path("."), accounts)
    assert accounts[0]["activeAction"] == "Intel"
    assert accounts[0]["nextTask"] == "Gather"
    assert accounts[0]["queuedCount"] == 3


def test_idle_queue_is_labeled_stopped():
    assert _profile_task_label({"queueKnown": True, "queueActive": False, "currentTask": ""}) == "Queue stopped"
    assert _profile_task_label({"queueKnown": True, "queueActive": True, "currentTask": ""}) == "Waiting"
