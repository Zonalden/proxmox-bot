from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

from bot import formatters as fmt
from bot import keyboards as kb
from proxmox.client import ProxmoxClient

logger = logging.getLogger(__name__)

SendFn = Callable[[int, str, str], Awaitable[None]]


class LiveMonitorManager:
    """Фоновый мониторинг Proxmox в реальном времени."""

    def __init__(self, pve: ProxmoxClient, interval: int = 5):
        self.pve = pve
        self.interval = interval
        self._sessions: dict[str, dict[str, Any]] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._senders: dict[str, SendFn] = {}
        self._last_hash: dict[str, str] = {}

    def register_sender(self, platform: str, send_fn: SendFn) -> None:
        self._senders[platform] = send_fn

    def _key(self, platform: str, user_id: int) -> str:
        return f"{platform}:{user_id}"

    def is_active(self, platform: str, user_id: int) -> bool:
        return self._key(platform, user_id) in self._sessions

    async def start(
        self,
        platform: str,
        user_id: int,
        chat_id: int,
        scope: str = "cluster",
        node: str | None = None,
    ) -> tuple[str, str]:
        key = self._key(platform, user_id)
        await self.stop(platform, user_id)

        self._sessions[key] = {
            "platform": platform,
            "user_id": user_id,
            "chat_id": chat_id,
            "scope": scope,
            "node": node,
        }
        self._last_hash.pop(key, None)

        text, keyboard = self._build_view(scope, node)
        self._tasks[key] = asyncio.create_task(self._loop(key), name=f"monitor-{key}")
        return text, keyboard

    async def stop(self, platform: str, user_id: int) -> None:
        key = self._key(platform, user_id)
        task = self._tasks.pop(key, None)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._sessions.pop(key, None)
        self._last_hash.pop(key, None)

    async def push_now(self, platform: str, user_id: int) -> tuple[str, str] | None:
        key = self._key(platform, user_id)
        session = self._sessions.get(key)
        if not session:
            return None
        text, keyboard = self._build_view(session["scope"], session.get("node"))
        await self._send(session, text, keyboard)
        return text, keyboard

    def _build_view(self, scope: str, node: str | None) -> tuple[str, str]:
        snapshot = self.pve.live_snapshot(node if scope == "node" else None)
        text = fmt.format_live_monitor(snapshot, scope, node)
        keyboard = kb.live_monitor_menu(scope, node)
        return text, keyboard

    def _snapshot_hash(self, snapshot: dict) -> str:
        payload = json.dumps(snapshot, sort_keys=True, default=str)
        return hashlib.md5(payload.encode()).hexdigest()

    async def _loop(self, key: str) -> None:
        try:
            while key in self._sessions:
                session = self._sessions[key]
                snapshot = self.pve.live_snapshot(
                    session.get("node") if session["scope"] == "node" else None
                )
                digest = self._snapshot_hash(snapshot)
                if digest != self._last_hash.get(key):
                    self._last_hash[key] = digest
                    text, keyboard = self._build_view(session["scope"], session.get("node"))
                    await self._send(session, text, keyboard)
                await asyncio.sleep(self.interval)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Monitor loop error for %s", key)

    async def _send(self, session: dict[str, Any], text: str, keyboard: str) -> None:
        platform = session["platform"]
        sender = self._senders.get(platform)
        if not sender:
            return
        await sender(session["chat_id"], text, keyboard)
