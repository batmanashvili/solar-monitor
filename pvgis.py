"""PVGIS baseline lookups + synthetic hourly expected output.

PVGIS gives us monthly averages per 1 kWp (E_d = avg kWh/day, E_m =
avg kWh/month). For an N-kW plant in month M the expected daily total
is `E_d(M) * N` kWh.

We do NOT have hourly PVGIS data, so for the per-hour expected kW we
distribute the daily total over a fixed daylight window via a cosine
bell. The bell integrates exactly to the daily total, so the comparison
is meaningful at the day scale even if any individual hour is approximate.

The daylight window is intentionally wide (06:00–19:00) to cover summer;
the bell smears the early/late shoulders thinner accordingly. Latitude
~41.6N, no astronomical sunrise calc — see roadmap.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
FILES: dict[str, Path] = {
    "ground_37": DATA_DIR / "pvgis_ground_37.json",
    "roof_3":    DATA_DIR / "pvgis_roof_3.json",
}

SUNRISE_HOUR = 6
SUNSET_HOUR = 19
DAYLIGHT_HOURS = SUNSET_HOUR - SUNRISE_HOUR


@lru_cache(maxsize=2)
def _load(key: str) -> dict:
    with FILES[key].open() as f:
        return json.load(f)


def daily_avg_kwh_per_kw(month: int, key: str) -> float:
    """Returns E_d (avg kWh/day per 1 kWp) for the given month."""
    for entry in _load(key)["outputs"]["monthly"]["fixed"]:
        if entry["month"] == month:
            return entry["E_d"]
    raise ValueError(f"month {month} not found in baseline {key}")


def expected_daily_kwh(month: int, peak_kw: float, key: str) -> float:
    """Daily kWh expected from a peak_kw plant in this month."""
    return daily_avg_kwh_per_kw(month, key) * peak_kw


def expected_kwh_for_days(month: int, peak_kw: float, key: str, days_elapsed: int) -> float:
    """expected_daily_kwh repeated over days_elapsed days.

    Used for month-to-date comparisons: a mid-month /m run only has actuals
    for the days that have happened so far, so expected must be prorated to
    the same number of days rather than compared against a full month.
    """
    return expected_daily_kwh(month, peak_kw, key) * days_elapsed


def expected_hour_kw(month: int, peak_kw: float, key: str, hour: int) -> float:
    """Cosine-bell expected power at the given hour-of-day.

    Integrates exactly to expected_daily_kwh over [SUNRISE_HOUR, SUNSET_HOUR).
    Returns 0 outside the daylight window.

    Math: integral of sin(π·u) du from 0 to 1 is 2/π, so a peak factor of
    π/2 normalises the bell to the daily total.
    """
    if not (SUNRISE_HOUR <= hour < SUNSET_HOUR):
        return 0.0
    daily_kwh = expected_daily_kwh(month, peak_kw, key)
    mid = (hour + 0.5 - SUNRISE_HOUR) / DAYLIGHT_HOURS
    return (math.pi / 2) * (daily_kwh / DAYLIGHT_HOURS) * math.sin(math.pi * mid)
