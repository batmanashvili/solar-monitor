"""Telegram Bot API helpers — group broadcasts and command replies."""
from __future__ import annotations

import logging

import requests

from config import GROUP_CHAT_ID, TG_TOKEN

log = logging.getLogger(__name__)

_API = f"https://api.telegram.org/bot{TG_TOKEN}"


def _post(payload: dict) -> None:
    try:
        r = requests.post(f"{_API}/sendMessage", data=payload, timeout=15)
        if not r.ok:
            log.warning("telegram send failed %s: %s", r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning("telegram send error: %r", e)


def send_to_group(text: str) -> None:
    _post({"chat_id": GROUP_CHAT_ID, "text": text, "parse_mode": "HTML"})


def reply(chat_id: int, text: str, reply_to: int | None = None) -> None:
    payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_to is not None:
        payload["reply_to_message_id"] = reply_to
    _post(payload)
