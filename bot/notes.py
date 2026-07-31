from __future__ import annotations

import json
from pathlib import Path

NOTES_FILE = Path(__file__).resolve().parent.parent / "data" / "notes.json"


def _load() -> dict[str, str]:
    if not NOTES_FILE.exists():
        return {}
    try:
        return json.loads(NOTES_FILE.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}


def _save(data: dict[str, str]) -> None:
    NOTES_FILE.parent.mkdir(parents=True, exist_ok=True)
    NOTES_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _key(node: str, vmid: int, guest_type: str) -> str:
    return f"{guest_type}:{node}:{vmid}"


def get_note(node: str, vmid: int, guest_type: str) -> str:
    return _load().get(_key(node, vmid, guest_type), "")


def set_note(node: str, vmid: int, guest_type: str, text: str) -> None:
    data = _load()
    key = _key(node, vmid, guest_type)
    if text.strip():
        data[key] = text.strip()
    else:
        data.pop(key, None)
    _save(data)
