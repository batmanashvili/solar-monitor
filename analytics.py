"""Per-plant status classification, magazia aggregation, fleet totals.

Pure functions over the raw API payloads — no I/O. The entry-point
scripts (check.py, summary.py) wire this to the API client and the
report builder.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from locale_ge import (
    SEVERITY,
    STATUS_HIGH,
    STATUS_NORMAL,
    STATUS_OFFLINE,
    STATUS_PARTIAL,
)
from plants import MAGAZIA_PEAK_KW, Plant
from pvgis import expected_daily_kwh, expected_hour_kw, expected_kwh_for_days

# --- Tunable thresholds ---------------------------------------------------

# Hourly classification is based on actual / expected ratio.
HOURLY_PARTIAL_RATIO = 0.5     # < 50% expected -> partial
HOURLY_HIGH_RATIO = 1.1        # > 110% expected -> high

# Daily classification mirrors hourly but with the daily totals.
DAILY_PARTIAL_RATIO = 0.5
DAILY_HIGH_RATIO = 1.1

# Anything below this during daylight is treated as offline.
OFFLINE_KW = 0.1
OFFLINE_KWH_DAILY = 0.5

# A reading older than this during daylight means the plant is silent —
# treat as offline regardless of the last reported value.
STALE_AFTER_SECONDS = 30 * 60

# Fleet-wide low-power alert: any plant producing below this during the
# alert window triggers a separate Georgian alert naming the offender(s).
LOW_POWER_ALERT_KW = 5.0
LOW_POWER_ALERT_HOUR_RANGE = (10, 18)

# Daylight bracket — kept consistent with pvgis SUNRISE_HOUR/SUNSET_HOUR.
DAYLIGHT_HOUR_RANGE = (6, 19)


# --- Result types ---------------------------------------------------------

@dataclass(frozen=True)
class PlantHourly:
    plant: Plant
    current_kw: float | None
    latest_ts: datetime | None
    expected_kw: float
    status: str


@dataclass(frozen=True)
class PlantDaily:
    plant: Plant
    actual_kwh: float | None
    expected_kwh: float
    status: str


@dataclass(frozen=True)
class PlantMonthly:
    plant: Plant
    actual_kwh: float | None
    expected_kwh: float
    status: str


@dataclass(frozen=True)
class FleetTotals:
    actual_kwh: float
    expected_kwh: float


# --- Helpers --------------------------------------------------------------

def latest_reading(records: list[dict]) -> tuple[float | None, datetime | None]:
    """Most recent live power (kW) + its timestamp from records[].

    Solarman's `generationPower` field is reported in WATTS — the
    frontend dashboard divides by 1000 before display. We do the same
    here so every kilowatt comparison downstream is apples-to-apples
    with `pvgis.expected_hour_kw`.
    """
    valid = [r for r in records if r.get("generationPower") is not None]
    if not valid:
        return None, None
    last = valid[-1]
    kw = float(last["generationPower"]) / 1000.0
    return kw, datetime.fromtimestamp(float(last["dateTime"]))


def in_daylight(hour: int) -> bool:
    return DAYLIGHT_HOUR_RANGE[0] <= hour < DAYLIGHT_HOUR_RANGE[1]


def current_weather_code(weather: list[dict] | None, now_ts: float) -> str | None:
    """Pick the weather entry closest in time to `now_ts`."""
    if not weather:
        return None
    closest = min(weather, key=lambda w: abs(float(w.get("datetime", 0)) - now_ts))
    return closest.get("weatherPic")


# --- Classifiers ----------------------------------------------------------

def classify_hourly(
    plant: Plant,
    current_kw: float | None,
    latest_ts: datetime | None,
    expected_kw: float,
    now: datetime,
) -> str:
    daylight = in_daylight(now.hour)

    if current_kw is None:
        return STATUS_OFFLINE if daylight else STATUS_NORMAL

    if daylight and latest_ts is not None:
        age = (now - latest_ts).total_seconds()
        if age > STALE_AFTER_SECONDS:
            return STATUS_OFFLINE

    if daylight and current_kw < OFFLINE_KW:
        return STATUS_OFFLINE

    if expected_kw <= 0:
        # Outside the bell curve (early morning / late evening) — don't compare.
        return STATUS_NORMAL

    ratio = current_kw / expected_kw
    if ratio < HOURLY_PARTIAL_RATIO:
        return STATUS_PARTIAL
    if ratio > HOURLY_HIGH_RATIO:
        return STATUS_HIGH
    return STATUS_NORMAL


def classify_daily(plant: Plant, actual_kwh: float | None, expected_kwh: float) -> str:
    if actual_kwh is None or actual_kwh < OFFLINE_KWH_DAILY:
        return STATUS_OFFLINE
    if expected_kwh <= 0:
        return STATUS_NORMAL
    ratio = actual_kwh / expected_kwh
    if ratio < DAILY_PARTIAL_RATIO:
        return STATUS_PARTIAL
    if ratio > DAILY_HIGH_RATIO:
        return STATUS_HIGH
    return STATUS_NORMAL


# --- Aggregation ---------------------------------------------------------

_VIRTUAL_MAGAZIA = Plant(
    id=0,
    name="magazia",
    peak_kw=MAGAZIA_PEAK_KW,
    region="Arali",
    mount="roof",
    slope_deg=3,
    baseline_key="roof_3",
    group=None,
)


def _worst(statuses: list[str]) -> str:
    return min(statuses, key=lambda s: SEVERITY[s])


def aggregate_magazia_hourly(rows: list[PlantHourly]) -> PlantHourly:
    pair = [r for r in rows if r.plant.group == "magazia"]
    if len(pair) != 2:
        raise ValueError(f"expected 2 magazia rows, got {len(pair)}")
    actual = sum((r.current_kw or 0.0) for r in pair)
    expected = sum(r.expected_kw for r in pair)
    # Latest_ts: most recent of the two (better signal of liveness)
    timestamps = [r.latest_ts for r in pair if r.latest_ts is not None]
    latest_ts = max(timestamps) if timestamps else None
    return PlantHourly(
        plant=_VIRTUAL_MAGAZIA,
        current_kw=actual if any(r.current_kw is not None for r in pair) else None,
        latest_ts=latest_ts,
        expected_kw=expected,
        status=_worst([r.status for r in pair]),
    )


def aggregate_magazia_daily(rows: list[PlantDaily]) -> PlantDaily:
    pair = [r for r in rows if r.plant.group == "magazia"]
    if len(pair) != 2:
        raise ValueError(f"expected 2 magazia rows, got {len(pair)}")
    actuals = [r.actual_kwh for r in pair if r.actual_kwh is not None]
    actual = sum(actuals) if actuals else None
    expected = sum(r.expected_kwh for r in pair)
    return PlantDaily(
        plant=_VIRTUAL_MAGAZIA,
        actual_kwh=actual,
        expected_kwh=expected,
        status=_worst([r.status for r in pair]),
    )


def aggregate_magazia_monthly(rows: list[PlantMonthly]) -> PlantMonthly:
    pair = [r for r in rows if r.plant.group == "magazia"]
    if len(pair) != 2:
        raise ValueError(f"expected 2 magazia rows, got {len(pair)}")
    actuals = [r.actual_kwh for r in pair if r.actual_kwh is not None]
    actual = sum(actuals) if actuals else None
    expected = sum(r.expected_kwh for r in pair)
    return PlantMonthly(
        plant=_VIRTUAL_MAGAZIA,
        actual_kwh=actual,
        expected_kwh=expected,
        status=_worst([r.status for r in pair]),
    )


def fleet_totals(rows: list[PlantDaily] | list[PlantMonthly]) -> FleetTotals:
    actual = sum((r.actual_kwh or 0.0) for r in rows)
    expected = sum(r.expected_kwh for r in rows)
    return FleetTotals(actual_kwh=actual, expected_kwh=expected)


# --- Fleet-wide low-power alert ------------------------------------------

@dataclass(frozen=True)
class LowPowerAlert:
    offenders: list[PlantHourly]   # plants whose current_kw < LOW_POWER_ALERT_KW


def low_power_alert(rows: list[PlantHourly], now: datetime) -> LowPowerAlert | None:
    """Surface any plant producing below LOW_POWER_ALERT_KW during the window.

    Plants with no data (current_kw is None) are *not* included here —
    they're already classified as გათიშული in the hourly report and
    re-flagging them every hour would be noise. This alert is for plants
    that are reporting but barely producing, e.g. one of the magazia
    inverters dying mid-day.
    """
    if not (LOW_POWER_ALERT_HOUR_RANGE[0] <= now.hour < LOW_POWER_ALERT_HOUR_RANGE[1]):
        return None
    offenders = [
        r for r in rows
        if r.current_kw is not None and r.current_kw < LOW_POWER_ALERT_KW
    ]
    if not offenders:
        return None
    return LowPowerAlert(offenders=offenders)


# --- Convenience: build per-plant rows from raw API payloads -------------

def build_hourly_rows(
    plants: list[Plant],
    day_records: dict[int, dict],
    now: datetime,
) -> list[PlantHourly]:
    rows: list[PlantHourly] = []
    for p in plants:
        record = day_records.get(p.id) or {}
        recs = record.get("records") or []
        cur, ts = latest_reading(recs)
        exp = expected_hour_kw(now.month, p.peak_kw, p.baseline_key, now.hour)
        status = classify_hourly(p, cur, ts, exp, now)
        rows.append(PlantHourly(p, cur, ts, exp, status))
    return rows


def build_daily_rows(
    plants: list[Plant],
    day_records: dict[int, dict],
    when: datetime,
) -> list[PlantDaily]:
    rows: list[PlantDaily] = []
    for p in plants:
        record = day_records.get(p.id) or {}
        stats = record.get("statistics") or {}
        actual = stats.get("generationValue")
        actual_f: float | None = None if actual is None else float(actual)
        exp = expected_daily_kwh(when.month, p.peak_kw, p.baseline_key)
        status = classify_daily(p, actual_f, exp)
        rows.append(PlantDaily(p, actual_f, exp, status))
    return rows


def build_monthly_rows(
    plants: list[Plant],
    month_records: dict[int, dict],
    when: datetime,
) -> list[PlantMonthly]:
    rows: list[PlantMonthly] = []
    for p in plants:
        record = month_records.get(p.id) or {}
        stats = record.get("statistics") or {}
        actual = stats.get("generationValue")
        actual_f: float | None = None if actual is None else float(actual)
        days_elapsed = len(record.get("records") or []) or when.day
        exp = expected_kwh_for_days(when.month, p.peak_kw, p.baseline_key, days_elapsed)
        status = classify_daily(p, actual_f, exp)
        rows.append(PlantMonthly(p, actual_f, exp, status))
    return rows
