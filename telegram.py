"""Telegram Bot API helpers — group broadcasts and command replies."""
from __future__ import annotations

import json
import logging

import requests

from config import GROUP_CHAT_ID, TG_TOKEN

log = logging.getLogger(__name__)

_API = f"https://api.telegram.org/bot{TG_TOKEN}"


def _post(payload: dict, method: str = "sendMessage") -> bool:
    try:
        r = requests.post(f"{_API}/{method}", data=payload, timeout=15)
        if not r.ok:
            log.warning("telegram send failed %s: %s", r.status_code, r.text[:200])
        return r.ok
    except requests.RequestException as e:
        log.warning("telegram send error: %r", e)
        return False


def send_to_group(text: str) -> None:
    _post({"chat_id": GROUP_CHAT_ID, "text": text, "parse_mode": "HTML"})


def reply(
    chat_id: int,
    text: str,
    reply_to: int | None = None,
    reply_markup: dict | None = None,
) -> None:
    payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "HTML"}
    if reply_to is not None:
        payload["reply_to_message_id"] = reply_to
    if reply_markup is not None:
        payload["reply_markup"] = json.dumps(reply_markup)
    _post(payload)


def answer_callback(callback_id: str, text: str = "") -> None:
    _post({"callback_query_id": callback_id, "text": text}, "answerCallbackQuery")


def edit_message(chat_id: int, message_id: int, text: str, reply_markup: dict) -> None:
    _post(
        {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text,
            "parse_mode": "HTML",
            "reply_markup": json.dumps(reply_markup),
        },
        "editMessageText",
    )


def set_group_commands(commands: list[tuple[str, str]]) -> bool:
    """Populate the "/" menu for group chats only (DMs keep their own list).

    Admins need their own scope: a list there overrides `all_group_chats`.
    """
    payload = json.dumps([{"command": c, "description": d} for c, d in commands])
    return all([
        _post({"commands": payload, "scope": json.dumps({"type": scope})}, "setMyCommands")
        for scope in ("all_group_chats", "all_chat_administrators")
    ])
