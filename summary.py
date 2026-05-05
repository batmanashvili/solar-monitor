#!/usr/bin/env python3
"""Daily: send today's total kWh."""
from __future__ import annotations

import sys
from datetime import datetime

from lib import TokenExpired, fetch_day_record, send_telegram


def main() -> int:
    now = datetime.now()
    try:
        data = fetch_day_record(now.year, now.month, now.day)
    except TokenExpired as e:
        send_telegram(f"⚠ Solar daily summary: {e} (refresh ~/.env)")
        return 1
    except Exception as e:
        send_telegram(f"⚠ Solar daily summary: fetch failed at {now:%H:%M} — {e!r}")
        return 1

    stats = data.get("statistics") or {}
    kwh = stats.get("generationValue")
    full_hours = stats.get("fullPowerHoursDay")

    if kwh is None:
        send_telegram(f"⚠ Solar daily summary: missing generationValue at {now:%H:%M}")
        return 1

    msg = f"☀ Daily solar — {now:%a %d %b}\nTotal today: <b>{kwh:.1f} kWh</b>"
    if full_hours is not None:
        msg += f"\nFull-sun-equivalent: {full_hours:.2f} h"
    send_telegram(msg)
    return 0


if __name__ == "__main__":
    sys.exit(main())
