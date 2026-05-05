#!/usr/bin/env python3
"""Hourly: alert if the most recent reading is below threshold during daylight."""
from __future__ import annotations

import sys
from datetime import datetime

from lib import TokenExpired, fetch_day_record, send_telegram

LOW_KW_THRESHOLD = 1.0
ALERT_HOUR_RANGE = (10, 16)


def main() -> int:
    now = datetime.now()
    if not (ALERT_HOUR_RANGE[0] <= now.hour < ALERT_HOUR_RANGE[1]):
        return 0

    try:
        data = fetch_day_record(now.year, now.month, now.day)
    except TokenExpired as e:
        send_telegram(f"⚠ Solar monitor: {e} (refresh from DevTools and update ~/.env)")
        return 1
    except Exception as e:
        send_telegram(f"⚠ Solar monitor: fetch failed at {now:%H:%M} — {e!r}")
        return 1

    valid = [r for r in data.get("records") or [] if r.get("generationPower") is not None]
    if not valid:
        return 0

    latest = valid[-1]
    kw = float(latest["generationPower"])
    ts = datetime.fromtimestamp(float(latest["dateTime"]))

    if kw < LOW_KW_THRESHOLD:
        send_telegram(
            f"⚠ Solar low: <b>{kw:.2f} kW</b> at {ts:%H:%M} "
            f"(threshold {LOW_KW_THRESHOLD} kW)"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
