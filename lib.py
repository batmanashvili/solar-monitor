"""Shared helpers for the solar-monitor agent (HTTP API replay)."""
import os
from pathlib import Path

import requests
from dotenv import load_dotenv

ROOT = Path(__file__).parent
ENV_FILE = ROOT / ".env"
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(exist_ok=True)

load_dotenv(ENV_FILE)

TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT = os.environ["TELEGRAM_CHAT_ID"]
SOLARMAN_TOKEN = os.environ["SOLARMAN_TOKEN"]
PLANT_ID = os.environ["SOLARMAN_PLANT_ID"]
BASE_URL = os.environ.get("SOLARMAN_BASE_URL", "https://globalpro.solarmanpv.com")

DEFAULT_HEADERS = {
    "accept": "application/json, text/plain, */*",
    "authorization": f"Bearer {SOLARMAN_TOKEN}",
    "referer": f"{BASE_URL}/station/main?id={PLANT_ID}",
    "user-agent": (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
    ),
}


class TokenExpired(RuntimeError):
    pass


def fetch_day_record(year: int, month: int, day: int) -> dict:
    """GET the day power record (statistics + hourly array)."""
    url = f"{BASE_URL}/maintain-s/history/power/{PLANT_ID}/record"
    r = requests.get(
        url,
        headers=DEFAULT_HEADERS,
        params={"year": year, "month": month, "day": day},
        timeout=20,
    )
    if r.status_code in (401, 403):
        raise TokenExpired(f"Solarman returned {r.status_code} — refresh SOLARMAN_TOKEN")
    r.raise_for_status()
    return r.json()


def send_telegram(text: str) -> None:
    r = requests.post(
        f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage",
        data={"chat_id": TG_CHAT, "text": text, "parse_mode": "HTML"},
        timeout=15,
    )
    r.raise_for_status()
