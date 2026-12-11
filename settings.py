"""Tiny persisted runtime settings, shared by bot.py and the cron jobs.

bot.py (long-poll service) writes, check.py (cron) reads, so the state
lives in a JSON file. Missing/corrupt file falls back to the defaults.
"""
from __future__ import annotations

import json
import os

from config import ROOT

SETTINGS_FILE = ROOT / "data" / "settings.json"

MODE_ALL = "all"
MODE_WARNINGS = "warnings"
MODES = (MODE_ALL, MODE_WARNINGS)


def get_mode() -> str:
    try:
        mode = json.loads(SETTINGS_FILE.read_text()).get("notify_mode")
    except (OSError, ValueError, AttributeError):
        return MODE_ALL
    return mode if mode in MODES else MODE_ALL


def set_mode(mode: str) -> None:
    if mode not in MODES:
        raise ValueError(f"unknown notify mode: {mode!r}")
    tmp = SETTINGS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps({"notify_mode": mode}))
    os.replace(tmp, SETTINGS_FILE)
