"""Manage a per-user LaunchAgent so CompanionAI starts at login.

The app runs as a script (``python -m companion_ai.app``), not a bundled
``.app``, so a LaunchAgent plist in ~/Library/LaunchAgents is the reliable way
to auto-start it. Enabling writes the plist and bootstraps it into the GUI
session; disabling boots it out and removes the file.
"""

from __future__ import annotations

import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = "co.chastel.companionai"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def _src_dir() -> str:
    # .../src/companion_ai/launch_agent.py  ->  .../src
    return str(Path(__file__).resolve().parents[1])


def is_enabled() -> bool:
    """True if the login item is installed."""
    return PLIST_PATH.exists()


def _launchctl(args: list[str]) -> None:
    # Best effort: already-loaded / not-loaded states are not fatal.
    try:
        subprocess.run(["launchctl", *args], check=False, capture_output=True)
    except Exception:
        pass


def enable() -> None:
    """Install and load the LaunchAgent."""
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LABEL,
        "ProgramArguments": [sys.executable, "-m", "companion_ai.app"],
        "EnvironmentVariables": {"PYTHONPATH": _src_dir()},
        "WorkingDirectory": str(Path(_src_dir()).parent),
        "RunAtLoad": True,
        "ProcessType": "Interactive",
    }
    with open(PLIST_PATH, "wb") as handle:
        plistlib.dump(plist, handle)
    domain = f"gui/{os.getuid()}"
    _launchctl(["bootout", f"{domain}/{LABEL}"])  # clear any stale instance
    _launchctl(["bootstrap", domain, str(PLIST_PATH)])


def disable() -> None:
    """Unload and remove the LaunchAgent."""
    _launchctl(["bootout", f"gui/{os.getuid()}/{LABEL}"])
    try:
        PLIST_PATH.unlink()
    except FileNotFoundError:
        pass
