from __future__ import annotations

import json
import logging

from vkbottle import API, Bot, GroupEventType, GroupTypes
from vkbottle.bot import Message

from bot import formatters as fmt
from bot import keyboards as kb
from bot.dispatcher import ProxmoxDispatcher
from bot.live_monitor import LiveMonitorManager
from config import Settings
from proxmox.client import ProxmoxClient

logger = logging.getLogger(__name__)


class VkProxmoxBot:
    def __init__(
        self,
        settings: Settings,
        dispatcher: ProxmoxDispatcher | None = None,
        monitor: LiveMonitorManager | None = None,
    ):
        self.settings = settings
        self.pve = ProxmoxClient(settings)
        self.dispatcher = dispatcher or ProxmoxDispatcher(self.pve)
        self.monitor = monitor or LiveMonitorManager(self.pve)
        self.api = API(settings.vk_group_token)
        self.bot = Bot(settings.vk_group_token)
        self.monitor.register_sender("vk", self._send_message)
        self._register_handlers()

    async def _send_message(self, chat_id: int, text: str, keyboard: str) -> None:
        await self.api.messages.send(
            peer_id=chat_id,
            message=text,
            keyboard=keyboard if keyboard != "cancel" else kb.main_menu(),
            random_id=0,
        )

    def _allowed(self, user_id: int) -> bool:
        if not self.settings.allowed_vk_users:
            return True
        return user_id in self.settings.allowed_vk_users

    async def _handle_action(self, action: str, payload: dict, user_id: int, chat_id: int) -> tuple[str, str]:
        if action == "monitor_start":
            scope = payload.get("scope", "cluster")
            node = payload.get("n")
            return await self.monitor.start("vk", user_id, chat_id, scope, node)

        if action == "monitor_stop":
            await self.monitor.stop("vk", user_id)
            return "🚪 Live Monitor остановлен", kb.main_menu()

        text, keyboard = self.dispatcher.dispatch(action, payload, "vk", user_id)
        return text, keyboard

    def _register_handlers(self) -> None:
        @self.bot.on.message(text=["/start", "start", "начать", "меню", "помощь", "/help"])
        async def cmd_start(message: Message):
            if not self._allowed(message.from_id):
                await message.answer("⛔ Доступ запрещён")
                return
            await message.answer(fmt.format_main_menu(), keyboard=kb.main_menu())

        @self.bot.on.message(text=["/terminal", "terminal", "терминал"])
        async def cmd_terminal(message: Message):
            if not self._allowed(message.from_id):
                await message.answer("⛔ Доступ запрещён")
                return
            text, keyboard = self.dispatcher.cmd_terminal("vk", message.from_id)
            await message.answer(text, keyboard=keyboard)

        @self.bot.on.message(text=["/monitor", "monitor", "live"])
        async def cmd_monitor(message: Message):
            if not self._allowed(message.from_id):
                await message.answer("⛔ Доступ запрещён")
                return
            text, keyboard = self.dispatcher.dispatch("monitor_menu", {}, "vk", message.from_id)
            await message.answer(text, keyboard=keyboard)

        @self.bot.on.message(text=["/exit", "exit", "выход"])
        async def cmd_exit(message: Message):
            if not self._allowed(message.from_id):
                return
            self.dispatcher.close_terminal("vk", message.from_id)
            await self.monitor.stop("vk", message.from_id)
            await message.answer("🚪 Сессия закрыта", keyboard=kb.main_menu())

        @self.bot.on.message(text="❌ Отмена")
        async def cmd_cancel(message: Message):
            self.dispatcher.pop_pending("vk", message.from_id)
            await message.answer("Отменено.", keyboard=kb.main_menu())

        @self.bot.on.raw_event(GroupEventType.MESSAGE_EVENT, dataclass=GroupTypes.MessageEvent)
        async def on_callback(event: GroupTypes.MessageEvent):
            user_id = event.object.user_id
            if not self._allowed(user_id):
                await self.api.messages.send_message_event_answer(
                    event_id=event.object.event_id,
                    user_id=user_id,
                    peer_id=event.object.peer_id,
                    event_data=json.dumps({"type": "show_snackbar", "text": "⛔ Доступ запрещён"}),
                )
                return

            try:
                payload = json.loads(event.object.payload)
            except (json.JSONDecodeError, TypeError):
                payload = {}

            action = payload.get("a", "menu")
            try:
                text, keyboard = await self._handle_action(
                    action, payload, user_id, event.object.peer_id
                )
            except Exception as e:
                logger.exception("VK callback error")
                text, keyboard = fmt.format_error(e), kb.back_menu()

            await self.api.messages.send(
                peer_id=event.object.peer_id,
                message=text,
                keyboard=keyboard if keyboard != "cancel" else kb.cancel_keyboard(),
                random_id=0,
            )
            await self.api.messages.send_message_event_answer(
                event_id=event.object.event_id,
                user_id=user_id,
                peer_id=event.object.peer_id,
            )

        @self.bot.on.message()
        async def on_text(message: Message):
            if not self._allowed(message.from_id):
                return

            text = (message.text or "").strip()

            terminal_result = self.dispatcher.handle_terminal_command("vk", message.from_id, text)
            if terminal_result:
                msg, keyboard = terminal_result
                await message.answer(msg, keyboard=keyboard)
                return

            if self.dispatcher.get_terminal_session("vk", message.from_id):
                return

            result = self.dispatcher.handle_pending_text("vk", message.from_id, text)
            if result:
                msg, keyboard = result
                await message.answer(
                    msg,
                    keyboard=keyboard if keyboard != "cancel" else kb.cancel_keyboard(),
                )
                return

            if self.dispatcher.get_pending("vk", message.from_id):
                await message.answer(
                    "Введите запрошенные данные или нажмите ❌ Отмена",
                    keyboard=kb.cancel_keyboard(),
                )
                return

            await message.answer(
                "Используйте /start, /terminal, /monitor или кнопки меню.",
                keyboard=kb.main_menu(),
            )

    async def run(self) -> None:
        logger.info("VK бот запущен")
        await self.bot.run_polling()
