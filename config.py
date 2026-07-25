"""Single point of `.env` loading for the agent.

All other modules import constants from here so we don't read the
filesystem more than once and don't repeat `os.environ` lookups.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).parent
load_dotenv(ROOT / ".env")

# --- Telegram --------------------------------------------------------------
TG_TOKEN: str = os.environ["TELEGRAM_BOT_TOKEN"]
GROUP_CHAT_ID: int = int(os.environ["TELEGRAM_CHAT_ID"])
AUTHORIZED_USERS: frozenset[int] = frozenset(
    int(x) for x in os.environ.get("TELEGRAM_AUTHORIZED_USERS", "").split(",") if x.strip()
)

# --- Solarman --------------------------------------------------------------
SOLARMAN_BASE_URL: str = os.environ.get("SOLARMAN_BASE_URL", "https://globalpro.solarmanpv.com")
SOLARMAN_TOKEN: str = os.environ["SOLARMAN_TOKEN"]
SOLARMAN_REFRESH_TOKEN: str = os.environ.get("SOLARMAN_REFRESH_TOKEN", "")

# Account-wide weather query params. Captured once from DevTools cURL —
# revisit if weather output drifts from reality.
SOLARMAN_REGION_NATION_ID: int = 81
SOLARMAN_TIMEZONE: str = "Asia/Muscat"
