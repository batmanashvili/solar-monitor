#!/usr/bin/env python3
"""Solar bot — long-polls Telegram, handles a small command set.

Routing rules:
- /s or /summary → today's total kWh. Allowed in group AND in DM, from anyone.
- /power        → live kW. Only in DM, only from TELEGRAM_AUTHORIZED_USERS.
- /help         → command list, anywhere.

Anything else, or restricted commands invoked outside their allowed
context, is silently ignored.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import datetime

import requests

from lib import TG_TOKEN, TokenExpired, fetch_day_record

AUTHORIZED_USERS = {
    int(x) for x in os.environ.get("TELEGRAM_AUTHORIZED_USERS", "").split(",") if x.strip()
}

API = f"https://api.telegram.org/bot{TG_TOKEN}"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("solar-bot")


def reply(chat_id: int, text: str, reply_to: int | None = None) -> None:
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_to is not None:
        payload["reply_to_message_id"] = reply_to
    try:
        r = requests.post(f"{API}/sendMessage", data=payload, timeout=15)
        if not r.ok:
            log.warning("telegram reply failed %s: %s", r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning("telegram reply error: %r", e)


def cmd_summary(chat_id: int, msg_id: int) -> None:
    now = datetime.now()
    try:
        data = fetch_day_record(now.year, now.month, now.day)
    except TokenExpired as e:
        reply(chat_id, f"⚠ {e}", msg_id)
        return
    except Exception as e:
        reply(chat_id, f"⚠ Fetch failed: {e!r}", msg_id)
        return

    stats = data.get("statistics") or {}
    kwh = stats.get("generationValue")
    full_hours = stats.get("fullPowerHoursDay")
    if kwh is None:
        reply(chat_id, "No data for today yet.", msg_id)
        return

    msg = f"☀ Solar — {now:%a %d %b}\nToday: <b>{kwh:.1f} kWh</b>"
    if full_hours is not None:
        msg += f"\nFull-sun-equivalent: {full_hours:.2f} h"
    reply(chat_id, msg, msg_id)


def cmd_power(chat_id: int, msg_id: int) -> None:
    now = datetime.now()
    try:
        data = fetch_day_record(now.year, now.month, now.day)
    except TokenExpired as e:
        reply(chat_id, f"⚠ {e}", msg_id)
        return
    except Exception as e:
        reply(chat_id, f"⚠ Fetch failed: {e!r}", msg_id)
        return

    valid = [r for r in data.get("records") or [] if r.get("generationPower") is not None]
    if not valid:
        reply(chat_id, "No live data yet today.", msg_id)
        return

    latest = valid[-1]
    kw = float(latest["generationPower"])
    ts = datetime.fromtimestamp(float(latest["dateTime"]))
    reply(chat_id, f"⚡ Live: <b>{kw:.2f} kW</b> at {ts:%H:%M}", msg_id)


def cmd_help(chat_id: int, msg_id: int, *, in_group: bool) -> None:
    lines = ["Commands:", "/s or /summary — today's total kWh"]
    if not in_group:
        lines.append("/power — current live kW (authorized users only)")
    reply(chat_id, "\n".join(lines), msg_id)


def handle_update(update: dict) -> None:
    msg = update.get("message")
    if not msg or "text" not in msg:
        return
    text = msg["text"].strip()
    if not text.startswith("/"):
        return

    chat = msg["chat"]
    chat_id = chat["id"]
    chat_type = chat.get("type", "")
    in_group = chat_type in ("group", "supergroup")
    msg_id = msg["message_id"]
    user_id = (msg.get("from") or {}).get("id")

    # Strip @BotName suffix that Telegram adds in group commands
    cmd = text.split()[0].lower()
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]

    if cmd in ("/s", "/summary"):
        cmd_summary(chat_id, msg_id)
    elif cmd == "/help":
        cmd_help(chat_id, msg_id, in_group=in_group)
    elif cmd == "/power":
        if in_group:
            return  # silent in groups
        if user_id not in AUTHORIZED_USERS:
            return  # silent for unauthorized
        cmd_power(chat_id, msg_id)
    # unknown commands: silent


def main() -> None:
    log.info("solar-bot starting (authorized=%s)", AUTHORIZED_USERS or "<none>")
    offset = 0
    while True:
        try:
            r = requests.get(
                f"{API}/getUpdates",
                params={
                    "offset": offset,
                    "timeout": 30,
                    "allowed_updates": '["message"]',
                },
                timeout=40,
            )
            r.raise_for_status()
            for update in r.json().get("result", []):
                offset = update["update_id"] + 1
                try:
                    handle_update(update)
                except Exception:
                    log.exception("update handler crashed; continuing")
        except requests.RequestException as e:
            log.warning("poll error: %r — sleeping 10s", e)
            time.sleep(10)


if __name__ == "__main__":
    main()
