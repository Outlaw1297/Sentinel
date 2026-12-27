"""Checks for the scripts shipped in a Sentinel release."""

from __future__ import annotations

import fnmatch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _release_scripts() -> list[Path]:
    patterns = [
        line.strip()
        for line in (ROOT / "build" / "dev-scripts.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    return [
        path
        for path in sorted((ROOT / "scripts").iterdir())
        if path.is_file()
        and path.suffix.lower() in {".ps1", ".py", ".bat"}
        and not any(fnmatch.fnmatch(path.name, pattern) for pattern in patterns)
    ]


def test_release_keeps_runtime_scripts_and_drops_probes():
    names = {path.name for path in _release_scripts()}
    for required in (
        "apply-update.ps1",
        "frostguard-process.ps1",
        "restart-headless.ps1",
        "runtime-root.ps1",
        "setup-wizard.ps1",
        "stack-splash.ps1",
        "stack-watcher.ps1",
        "start-gnbot-stack.ps1",
        "start-stack.ps1",
        "tray-app.ps1",
    ):
        assert required in names
    assert not any(name.startswith(("probe-", "probe_", "dump-", "inspect-")) for name in names)


def test_release_powershell_is_readable_by_windows_powershell():
    # Windows PowerShell 5.1 reads BOM-less files as ANSI, which can break strings.
    for path in _release_scripts():
        if path.suffix.lower() != ".ps1":
            continue
        data = path.read_bytes()
        if data.startswith(b"\xef\xbb\xbf"):
            continue
        assert data.isascii(), f"{path.name} has non-ASCII text and no UTF-8 BOM"
