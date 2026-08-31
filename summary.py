#!/usr/bin/env python3
"""Daily cron job (20:00): post the Georgian end-of-day summary."""
from __future__ import annotations

import sys
from datetime import datetime

import solarman
from analytics import build_daily_rows, current_weather_code
from plants import PLANTS, PLANTS_BY_ID
from reports import build_daily_report
from telegram import send_to_group


def main() -> int:
    now = datetime.now()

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
        send_to_group(f"⚠ დღიური ანგარიშის შეცდომა: {e!r}")
        return 1

    weather_code = current_weather_code(weather, now.timestamp())
    daily = build_daily_rows(list(PLANTS), records, now)
    send_to_group(build_daily_report(now, daily, weather_code))
    return 0


if __name__ == "__main__":
    sys.exit(main())
