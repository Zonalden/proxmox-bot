#!/usr/bin/env python3
"""Бот для управления Proxmox VE через VK и/или Telegram."""

from __future__ import annotations

import asyncio
import logging
import sys

from bot.dispatcher import ProxmoxDispatcher
from bot.live_monitor import LiveMonitorManager
from bot.telegram_bot import TelegramProxmoxBot
from bot.vk_bot import VkProxmoxBot
from config import load_settings
from proxmox.client import ProxmoxClient


async def run_bots() -> None:
    settings = load_settings()
    pve = ProxmoxClient(settings)
    dispatcher = ProxmoxDispatcher(pve)
    monitor = LiveMonitorManager(pve)

    tasks = []

    if settings.enable_vk:
        vk_bot = VkProxmoxBot(settings, dispatcher=dispatcher, monitor=monitor)
        tasks.append(asyncio.create_task(vk_bot.run(), name="vk-bot"))

    if settings.enable_telegram:
        tg_bot = TelegramProxmoxBot(settings, dispatcher=dispatcher, monitor=monitor)
        tasks.append(asyncio.create_task(tg_bot.run(), name="telegram-bot"))

    platforms = []
    if settings.enable_vk:
        platforms.append("VK")
    if settings.enable_telegram:
        platforms.append("Telegram")
    logging.info("Запуск: %s", " + ".join(platforms))

    await asyncio.gather(*tasks)


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        asyncio.run(run_bots())
    except (KeyError, ValueError) as e:
        print(f"Ошибка конфигурации: {e}")
        print("Скопируйте .env.example в .env и заполните параметры.")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nОстановлено.")


if __name__ == "__main__":
    main()
