#!/usr/bin/env python3
"""Telegram bot — long-polls, handles /s, /m, /power, /help.

Routing rules (per spec):
- /s, /summary  → daily Georgian summary. Anyone, anywhere.
- /m            → month-to-date Georgian summary. Anyone, anywhere.
- /mode         → group only: pick hourly notification mode (all / warnings
                  only) via inline buttons. Any group member. Silent in DM.
- /power        → live per-plant kW table. DM only, AUTHORIZED_USERS only.
- /help         → command list (Georgian in groups, English in DM).
- Anything else → silent.

Non-authorized /power attempts and unknown commands are dropped silently
to avoid noise, especially in groups.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime

import requests

import solarman
from analytics import (
    build_daily_rows,
    build_monthly_rows,
    current_weather_code,
    latest_reading,
)
from config import AUTHORIZED_USERS, TG_TOKEN
from plants import PLANTS, PLANTS_BY_ID
from reports import build_daily_report, build_monthly_report
from settings import MODE_ALL, MODE_WARNINGS, get_mode, set_mode
from telegram import answer_callback, edit_message, reply, set_group_commands

API = f"https://api.telegram.org/bot{TG_TOKEN}"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("solar-bot")


# --- Command handlers ----------------------------------------------------

def cmd_summary(chat_id: int, msg_id: int) -> None:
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
        reply(chat_id, f"⚠ {name}-ზე წვდომა შეზღუდულია (access_denied) — შეამოწმეთ plant ID/sharing Solarman-ზე", msg_id)
        return
    except solarman.TokenExpired as e:
        reply(chat_id, f"⚠ {e}", msg_id)
        return
    except Exception as e:
        reply(chat_id, f"⚠ შეცდომა: {e!r}", msg_id)
        return

    weather_code = current_weather_code(weather, now.timestamp())
    daily = build_daily_rows(list(PLANTS), records, now)
    reply(chat_id, build_daily_report(now, daily, weather_code), msg_id)


def cmd_month(chat_id: int, msg_id: int) -> None:
    now = datetime.now()
    try:
        records = {
            p.id: solarman.fetch_month_record(p.id, now.year, now.month)
            for p in PLANTS
        }
    except solarman.PlantAccessDenied as e:
        name = PLANTS_BY_ID.get(e.plant_id)
        name = name.name if name else e.plant_id
        reply(chat_id, f"⚠ {name}-ზე წვდომა შეზღუდულია (access_denied) — შეამოწმეთ plant ID/sharing Solarman-ზე", msg_id)
        return
    except solarman.TokenExpired as e:
        reply(chat_id, f"⚠ {e}", msg_id)
        return
    except Exception as e:
        reply(chat_id, f"⚠ შეცდომა: {e!r}", msg_id)
        return

    monthly = build_monthly_rows(list(PLANTS), records, now)
    reply(chat_id, build_monthly_report(now, monthly), msg_id)


def cmd_power(chat_id: int, msg_id: int) -> None:
    """Per-plant live kW — DM only, in English (DM is multilingual per spec)."""
    now = datetime.now()
    try:
        records = {
            p.id: solarman.fetch_day_record(p.id, now.year, now.month, now.day)
            for p in PLANTS
        }
    except solarman.PlantAccessDenied as e:
        name = PLANTS_BY_ID.get(e.plant_id)
        name = name.name if name else e.plant_id
        reply(chat_id, f"⚠ {name}-ზე წვდომა შეზღუდულია (access_denied) — შეამოწმეთ plant ID/sharing Solarman-ზე", msg_id)
        return
    except solarman.TokenExpired as e:
        reply(chat_id, f"⚠ {e}", msg_id)
        return
    except Exception as e:
        reply(chat_id, f"⚠ {e!r}", msg_id)
        return

    lines = [f"⚡ <b>Live @ {now:%H:%M}</b>"]
    for p in PLANTS:
        recs = (records.get(p.id) or {}).get("records") or []
        kw, ts = latest_reading(recs)
        if kw is None:
            lines.append(f"  {p.name}: no data")
        else:
            ratio = kw / p.peak_kw * 100
            lines.append(f"  {p.name}: {kw:.1f} kW / {p.peak_kw:.0f} ({ratio:.0f}%) — {ts:%H:%M}")
    reply(chat_id, "\n".join(lines), msg_id)


HELP_GE = (
    "ბრძანებები:\n"
    "/s ან /summary — დღიური ანგარიში\n"
    "/m — თვიური ანგარიში\n"
    "/mode — შეტყობინებების რეჟიმი\n"
    "/help — ეს შეტყობინება"
)

GROUP_COMMANDS = [
    ("s", "დღიური ანგარიში"),
    ("m", "თვიური ანგარიში"),
    ("mode", "შეტყობინებების რეჟიმი"),
    ("help", "ბრძანებების სია"),
]

HELP_EN = (
    "Commands:\n"
    "/s or /summary — daily summary (Georgian)\n"
    "/m — month-to-date summary (Georgian)\n"
    "/power — live per-plant kW (DM, authorized users only)\n"
    "/help — this list"
)


# --- Notification mode (group only) --------------------------------------

MODE_LABELS = {
    MODE_ALL: "🔔 ყველა შეტყობინება",
    MODE_WARNINGS: "⚠️ მხოლოდ გაფრთხილებები",
}
CALLBACK_PREFIX = "mode:"


def _mode_view() -> tuple[str, dict]:
    current = get_mode()
    text = f"შეტყობინებების რეჟიმი: <b>{MODE_LABELS[current]}</b>"
    keyboard = {
        "inline_keyboard": [
            [{
                "text": ("✅ " if m == current else "") + label,
                "callback_data": CALLBACK_PREFIX + m,
            }]
            for m, label in MODE_LABELS.items()
        ]
    }
    return text, keyboard


def cmd_mode(chat_id: int, msg_id: int) -> None:
    text, keyboard = _mode_view()
    reply(chat_id, text, msg_id, reply_markup=keyboard)


def handle_callback(cb: dict) -> None:
    data = cb.get("data") or ""
    msg = cb.get("message") or {}
    chat = msg.get("chat") or {}
    if not data.startswith(CALLBACK_PREFIX) or chat.get("type") not in ("group", "supergroup"):
        answer_callback(cb["id"])
        return
    mode = data[len(CALLBACK_PREFIX):]
    if mode not in MODE_LABELS:
        answer_callback(cb["id"])
        return
    changed = mode != get_mode()
    set_mode(mode)
    answer_callback(cb["id"], "რეჟიმი შეიცვალა" if changed else "")
    if changed:
        text, keyboard = _mode_view()
        edit_message(chat["id"], msg["message_id"], text, keyboard)


# --- Update dispatcher ---------------------------------------------------

def handle(update: dict) -> None:
    if "callback_query" in update:
        handle_callback(update["callback_query"])
        return
    msg = update.get("message")
    if not msg or "text" not in msg:
        return
    text = msg["text"].strip()
    if not text.startswith("/"):
        return

    chat = msg["chat"]
    chat_id = chat["id"]
    in_group = chat.get("type", "") in ("group", "supergroup")
    msg_id = msg["message_id"]
    user_id = (msg.get("from") or {}).get("id")

    cmd = text.split()[0].lower()
    if "@" in cmd:
        cmd = cmd.split("@", 1)[0]

    if cmd in ("/s", "/summary"):
        cmd_summary(chat_id, msg_id)
    elif cmd == "/m":
        cmd_month(chat_id, msg_id)
    elif cmd == "/mode":
        if in_group:  # silent in DM
            cmd_mode(chat_id, msg_id)
    elif cmd == "/help":
        reply(chat_id, HELP_GE if in_group else HELP_EN, msg_id)
    elif cmd == "/power":
        if in_group:
            return  # silent in group
        if user_id not in AUTHORIZED_USERS:
            return  # silent for unauthorized
        cmd_power(chat_id, msg_id)
    # everything else: silent


# --- Long-poll loop ------------------------------------------------------

def main() -> None:
    log.info("solar-bot starting (authorized=%s)", AUTHORIZED_USERS or "<none>")
    offset = 0
    menu_registered = False
    while True:
        # Retried until it succeeds: the network may not be up yet at boot.
        if not menu_registered:
            menu_registered = set_group_commands(GROUP_COMMANDS)
        try:
            r = requests.get(
                f"{API}/getUpdates",
                params={
                    "offset": offset,
                    "timeout": 30,
                    "allowed_updates": '["message", "callback_query"]',
                },
                timeout=40,
            )
            r.raise_for_status()
            for update in r.json().get("result", []):
                offset = update["update_id"] + 1
                try:
                    handle(update)
                except Exception:
                    log.exception("update handler crashed; continuing")
        except requests.RequestException as e:
            log.warning("poll error: %r — sleeping 10s", e)
            time.sleep(10)


if __name__ == "__main__":
    main()
