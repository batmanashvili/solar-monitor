#!/usr/bin/env python3
"""Hourly cron job: post the Georgian fleet status report.

Runs every hour at :00; only emits a message during the daylight window
[ALERT_HOUR_RANGE]. Outside of it the script returns immediately so we
don't spam the group at night.

If either magazia30 or magazia50 dips below the alert threshold during
the working window, an additional Georgian alert is posted naming the
specific offender (per SOLAR_PLANTS.md spec).

The group can switch to "warnings only" mode (see settings.py, /mode in
bot.py): the hourly report is then posted only when a plant is offline or
partial; the low-power alert and error messages are always posted.
"""
from __future__ import annotations

import sys
from datetime import datetime

import solarman
from analytics import (
    build_hourly_rows,
    current_weather_code,
    low_power_alert,
)
from locale_ge import STATUS_OFFLINE, STATUS_PARTIAL
from plants import PLANTS, PLANTS_BY_ID
from reports import build_hourly_report, build_low_power_alert
from settings import MODE_ALL, get_mode
from telegram import send_to_group

ALERT_HOUR_RANGE = (10, 17)  # post at 10:00..16:00 inclusive


def main() -> int:
    now = datetime.now()
    if not (ALERT_HOUR_RANGE[0] <= now.hour < ALERT_HOUR_RANGE[1]):
        return 0

    try:
        records = {
            p.id: solarman.fetch_day_record(p.id, now.year, now.month, now.day)
            for p in PLANTS
        }
        weather = solarman.fetch_weather(now.year, now.month, now.day)
    except solarman.PlantAccessDenied as e:
        name = PLANTS_BY_ID.get(e.plant_id)
        name = name.name if name else e.plant_id
        send_to_group(f"⚠ {name}-ზე წვდომა შეზღუდულია (access_denied) — შეამოწმეთ plant ID/sharing Solarman-ზე")
        return 1
    except solarman.TokenExpired as e:
        send_to_group(f"⚠ {e}")
        return 1
    except Exception as e:
        send_to_group(f"⚠ ანგარიშის მოპოვებისას შეცდომა: {e!r}")
        return 1

    weather_code = current_weather_code(weather, now.timestamp())
    hourly = build_hourly_rows(list(PLANTS), records, now)

    # "warnings" mode: the routine report goes out only if a plant needs attention.
    has_problem = any(r.status in (STATUS_OFFLINE, STATUS_PARTIAL) for r in hourly)
    if get_mode() == MODE_ALL or has_problem:
        send_to_group(build_hourly_report(now, hourly, weather_code))

    alert = low_power_alert(hourly, now)
    if alert:
        send_to_group(build_low_power_alert(alert, now))

    return 0


if __name__ == "__main__":
    sys.exit(main())
