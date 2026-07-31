from __future__ import annotations

import json
import threading
from typing import Any

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

_lock = threading.Lock()
_counter = 0
_store: dict[str, dict[str, Any]] = {}


def register_payload(payload: dict[str, Any]) -> str:
    global _counter
    with _lock:
        _counter += 1
        key = str(_counter)
        _store[key] = payload
        if len(_store) > 5000:
            for old_key in list(_store.keys())[:1000]:
                _store.pop(old_key, None)
        return key


def resolve_callback(data: str) -> dict[str, Any] | None:
    return _store.get(data)


def rows_from_vk_keyboard(vk_json: str) -> list[list[tuple[str, dict[str, Any]]]]:
    if vk_json == "cancel":
        return []

    data = json.loads(vk_json)
    rows: list[list[tuple[str, dict[str, Any]]]] = []
    for row in data.get("buttons", []):
        buttons: list[tuple[str, dict[str, Any]]] = []
        for btn in row:
            action = btn.get("action", {})
            if action.get("type") == "callback":
                payload = json.loads(action["payload"])
                buttons.append((action["label"], payload))
            elif action.get("type") == "text":
                buttons.append((action["label"], {"a": "cancel"}))
        if buttons:
            rows.append(buttons)
    return rows


def to_inline_markup(vk_json: str) -> InlineKeyboardMarkup | None:
    if vk_json == "cancel":
        return None

    rows = rows_from_vk_keyboard(vk_json)
    keyboard: list[list[InlineKeyboardButton]] = []

    for row in rows:
        tg_row: list[InlineKeyboardButton] = []
        for label, payload in row:
            cb_id = register_payload(payload)
            tg_row.append(InlineKeyboardButton(text=label, callback_data=cb_id))
        keyboard.append(tg_row)

    return InlineKeyboardMarkup(inline_keyboard=keyboard) if keyboard else None


def cancel_markup() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Отмена")]],
        resize_keyboard=True,
        one_time_keyboard=True,
    )
