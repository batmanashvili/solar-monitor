"""Solarman Business HTTP API client (XHR replay).

We do not drive a browser — Solarman's anti-bot rejects every flavour of
Playwright we tried. Instead this module replays the dashboard's own
authenticated XHRs with a JWT bearer token captured once from DevTools
"Copy as cURL". When the token rotates (~every 2 months), one of these
calls will return 401 and we raise `TokenExpired`.
"""
from __future__ import annotations

import requests

from config import (
    SOLARMAN_BASE_URL,
    SOLARMAN_REGION_NATION_ID,
    SOLARMAN_TIMEZONE,
    SOLARMAN_TOKEN,
)


class TokenExpired(RuntimeError):
    """Raised when the API returns 401/403 — refresh the JWT."""


_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "authorization": f"Bearer {SOLARMAN_TOKEN}",
    "user-agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
    ),
}


def _get(url: str, params: dict | None = None) -> dict:
    r = requests.get(url, headers=_HEADERS, params=params, timeout=20)
    if r.status_code in (401, 403):
        raise TokenExpired(f"{r.status_code} from {url} — refresh SOLARMAN_TOKEN")
    r.raise_for_status()
    return r.json()


def fetch_day_record(plant_id: int, year: int, month: int, day: int) -> dict:
    """Power record for a single plant on a single day.

    Returns a dict with:
      - statistics.generationValue  (today's total kWh)
      - statistics.fullPowerHoursDay
      - records[]                   (5-min granular readings; latest entry =
                                     most recent live power as generationPower kW)
    """
    url = f"{SOLARMAN_BASE_URL}/maintain-s/history/power/{plant_id}/record"
    return _get(url, {"year": year, "month": month, "day": day})


def fetch_weather(year: int, month: int, day: int) -> dict:
    """Account-wide weather record for the day.

    Solarman returns one weather feed per account, not per plant. The
    region/timezone come from the user's account settings (currently
    Asia/Muscat per the captured cURL — to be revisited if accuracy
    drifts).
    """
    url = f"{SOLARMAN_BASE_URL}/weather-s/weather/record/day"
    return _get(
        url,
        {
            "year": year,
            "month": month,
            "day": day,
            "regionNationId": SOLARMAN_REGION_NATION_ID,
            "timezone": SOLARMAN_TIMEZONE,
        },
    )
