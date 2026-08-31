"""Solarman Business HTTP API client (XHR replay).

We do not drive a browser — Solarman's anti-bot rejects every flavour of
Playwright we tried. Instead this module replays the dashboard's own
authenticated XHRs with a JWT bearer token. When the access token expires
(~24h), we use the long-lived refresh token (valid ~6 months) to get a new
one automatically and persist it back to .env.
"""
from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

import requests

from config import (
    SOLARMAN_BASE_URL,
    SOLARMAN_REFRESH_TOKEN,
    SOLARMAN_REGION_NATION_ID,
    SOLARMAN_TIMEZONE,
    SOLARMAN_TOKEN,
    ROOT,
)

logger = logging.getLogger(__name__)


class TokenExpired(RuntimeError):
    """Raised when the API returns 401/403 and no refresh token is available."""


class PlantAccessDenied(RuntimeError):
    """Raised when Solarman returns {"code": "access_denied"} for a specific
    plant — the account/token is valid (other plants on it still work), but
    this plant_id is no longer authorized. Usually means the plant's ID
    changed or its sharing/ownership was revoked on the Solarman dashboard —
    not a token problem, so refreshing won't fix it.
    """

    def __init__(self, plant_id: int, url: str):
        self.plant_id = plant_id
        super().__init__(f"access_denied for plant {plant_id} ({url}) — check plant ID / sharing on Solarman dashboard")


# Mutable access token — updated in-process when auto-refresh succeeds.
_access_token: str = SOLARMAN_TOKEN
_refresh_token: str = SOLARMAN_REFRESH_TOKEN

# Serializes refreshes so a burst of 401/403s triggers exactly one token
# exchange; callers that lose the race just retry with the token the
# winner obtained instead of refreshing again themselves.
_refresh_lock = threading.Lock()

_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
)


def _headers() -> dict:
    return {
        "accept": "application/json, text/plain, */*",
        "authorization": f"Bearer {_access_token}",
        "user-agent": _UA,
    }


def _do_refresh() -> bool:
    """Exchange the refresh token for a new access token. Returns True on success."""
    global _access_token, _refresh_token
    if not _refresh_token:
        return False
    try:
        r = requests.post(
            f"{SOLARMAN_BASE_URL}/oauth2-s/oauth/token",
            headers={
                "content-type": "application/x-www-form-urlencoded",
                "user-agent": _UA,
                "log-area": "EU",
                "log-channel": "Web",
                "log-platform-code": "SOLARMAN_BUSINESS",
            },
            data={
                "grant_type": "refresh_token",
                "refresh_token": _refresh_token,
                "client_id": "test",
            },
            timeout=20,
        )
        if not r.ok:
            logger.warning("token refresh failed: %s %s", r.status_code, r.text)
            return False
        data = r.json()
        new_access = data.get("access_token", "")
        new_refresh = data.get("refresh_token", _refresh_token)
        if not new_access:
            return False
        _access_token = new_access
        _refresh_token = new_refresh
        _persist_tokens(new_access, new_refresh)
        logger.info("access token auto-refreshed successfully")
        return True
    except Exception as e:
        logger.warning("token refresh error: %s", e)
        return False


def _persist_tokens(access: str, refresh: str) -> None:
    """Write updated tokens back to .env so they survive a restart."""
    env_path = ROOT / ".env"
    text = env_path.read_text()
    text = re.sub(r"(?m)^SOLARMAN_TOKEN=.*$", f"SOLARMAN_TOKEN={access}", text)
    text = re.sub(r"(?m)^SOLARMAN_REFRESH_TOKEN=.*$", f"SOLARMAN_REFRESH_TOKEN={refresh}", text)
    env_path.write_text(text)


def _error_code(r: requests.Response) -> str | None:
    """Best-effort read of Solarman's {"code": "..."} error body."""
    try:
        return r.json().get("code")
    except ValueError:
        return None


def _get(url: str, params: dict | None = None, plant_id: int | None = None) -> dict:
    token_used = _access_token
    r = requests.get(url, headers=_headers(), params=params, timeout=20)
    if r.status_code in (401, 403):
        if _error_code(r) == "access_denied" and plant_id is not None:
            # Not a token problem — refreshing won't help (verified: a
            # freshly-refreshed token still gets access_denied for a plant
            # the account no longer has access to). Fail fast and name the
            # plant so it's obvious this needs a dashboard/plants.py check,
            # not a token refresh.
            raise PlantAccessDenied(plant_id, url)
        with _refresh_lock:
            if _access_token != token_used:
                # Another call already refreshed while we were waiting for
                # the lock — reuse that token instead of refreshing again.
                refreshed = True
            else:
                refreshed = _do_refresh()
        if refreshed:
            r = requests.get(url, headers=_headers(), params=params, timeout=20)
            if r.status_code in (401, 403):
                if _error_code(r) == "access_denied" and plant_id is not None:
                    raise PlantAccessDenied(plant_id, url)
                raise TokenExpired(f"{r.status_code} after token refresh — refresh_token may be expired")
        else:
            raise TokenExpired(f"{r.status_code} from {url} — refresh SOLARMAN_TOKEN or SOLARMAN_REFRESH_TOKEN")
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
    return _get(url, {"year": year, "month": month, "day": day}, plant_id=plant_id)


def fetch_month_record(plant_id: int, year: int, month: int) -> dict:
    """Power record for a single plant across a calendar month (to date).

    Returns a dict with:
      - statistics.generationValue  (month-to-date total kWh)
      - records[]                   (one entry per elapsed day: day,
                                     generationValue, fullPowerHoursDay)
    """
    url = f"{SOLARMAN_BASE_URL}/maintain-s/history/power/{plant_id}/stats/month"
    return _get(url, {"year": year, "month": month}, plant_id=plant_id)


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
