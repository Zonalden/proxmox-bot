from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.filters import Command, CommandStart, or_f
from aiogram.types import CallbackQuery, Message

from bot import formatters as fmt
from bot import keyboards as kb
from bot.dispatcher import ProxmoxDispatcher
from bot.live_monitor import LiveMonitorManager
from bot.tg_keyboards import cancel_markup, resolve_callback, to_inline_markup
from config import Settings
from proxmox.client import ProxmoxClient

logger = logging.getLogger(__name__)


def _make_telegram_bot(settings: Settings) -> Bot:
    if settings.telegram_proxy_resolved:
        session = AiohttpSession(proxy=settings.telegram_proxy_resolved)
        logger.info("Telegram: используется прокси (VK без прокси)")
        return Bot(token=settings.telegram_bot_token, session=session)
    if settings.mtproto_proxy:
        logger.warning(
            "Telegram: задан tg:// MTProto, укажите TELEGRAM_MTPROXY_SOCKS=socks5://mtg:1080"
        )
    return Bot(token=settings.telegram_bot_token)


class TelegramProxmoxBot:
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
        self.bot = _make_telegram_bot(settings)
        self.dp = Dispatcher()
        self.router = Router()
        self.monitor.register_sender("telegram", self._send_message)
        self._register_handlers()
        self.dp.include_router(self.router)

    async def _send_message(self, chat_id: int, text: str, keyboard: str) -> None:
        markup = to_inline_markup(keyboard)
        await self.bot.send_message(chat_id, text, reply_markup=markup)

    def _allowed(self, user_id: int) -> bool:
        if not self.settings.allowed_telegram_users:
            return True
        return user_id in self.settings.allowed_telegram_users

    async def _handle_action(
        self, action: str, payload: dict, user_id: int, chat_id: int
    ) -> tuple[str, str]:
        if action == "monitor_start":
            scope = payload.get("scope", "cluster")
            node = payload.get("n")
            return await self.monitor.start("telegram", user_id, chat_id, scope, node)

        if action == "monitor_stop":
            await self.monitor.stop("telegram", user_id)
            return "🚪 Live Monitor остановлен", kb.main_menu()

        return self.dispatcher.dispatch(action, payload, "telegram", user_id)

    def _register_handlers(self) -> None:
        @self.router.message(or_f(CommandStart(), Command("help"), Command("menu")))
        async def cmd_start(message: Message):
            if not self._allowed(message.from_user.id):
                await message.answer("⛔ Доступ запрещён")
                return
            await message.answer(
                fmt.format_main_menu(),
                reply_markup=to_inline_markup(kb.main_menu()),
            )

        @self.router.message(Command("terminal"))
        async def cmd_terminal(message: Message):
            if not self._allowed(message.from_user.id):
                await message.answer("⛔ Доступ запрещён")
                return
            text, keyboard = self.dispatcher.cmd_terminal("telegram", message.from_user.id)
            await message.answer(text, reply_markup=to_inline_markup(keyboard))

        @self.router.message(Command("monitor"))
        async def cmd_monitor(message: Message):
            if not self._allowed(message.from_user.id):
                await message.answer("⛔ Доступ запрещён")
                return
            text, keyboard = self.dispatcher.dispatch(
                "monitor_menu", {}, "telegram", message.from_user.id
            )
            await message.answer(text, reply_markup=to_inline_markup(keyboard))

        @self.router.message(Command("exit"))
        async def cmd_exit(message: Message):
            if not self._allowed(message.from_user.id):
                return
            self.dispatcher.close_terminal("telegram", message.from_user.id)
            await self.monitor.stop("telegram", message.from_user.id)
            await message.answer("🚪 Сессия закрыта", reply_markup=to_inline_markup(kb.main_menu()))

        @self.router.message(F.text == "❌ Отмена")
        async def cmd_cancel(message: Message):
            self.dispatcher.pop_pending("telegram", message.from_user.id)
            await message.answer(
                "Отменено.",
                reply_markup=to_inline_markup(kb.main_menu()),
            )

        @self.router.callback_query()
        async def on_callback(query: CallbackQuery):
            user_id = query.from_user.id
            if not self._allowed(user_id):
                await query.answer("⛔ Доступ запрещён", show_alert=True)
                return

            payload = resolve_callback(query.data or "")
            if not payload:
                await query.answer("Сессия устарела, нажмите /start", show_alert=True)
                return

            action = payload.get("a", "menu")
            if action == "cancel":
                self.dispatcher.pop_pending("telegram", user_id)
                await query.message.answer("Отменено.", reply_markup=to_inline_markup(kb.main_menu()))
                await query.answer()
                return

            try:
                text, keyboard = await self._handle_action(
                    action, payload, user_id, query.message.chat.id
                )
            except Exception as e:
                logger.exception("Telegram callback error")
                text, keyboard = fmt.format_error(e), kb.back_menu()

            if keyboard == "cancel":
                await query.message.answer(text, reply_markup=cancel_markup())
                await query.answer()
                return

            markup = to_inline_markup(keyboard)
            await query.message.edit_text(text, reply_markup=markup)
            await query.answer()

        @self.router.message()
        async def on_text(message: Message):
            if not self._allowed(message.from_user.id):
                return

            text = (message.text or "").strip()

            terminal_result = self.dispatcher.handle_terminal_command(
                "telegram", message.from_user.id, text
            )
            if terminal_result:
                msg, keyboard = terminal_result
                await message.answer(msg, reply_markup=to_inline_markup(keyboard))
                return

            if self.dispatcher.get_terminal_session("telegram", message.from_user.id):
                return

            result = self.dispatcher.handle_pending_text("telegram", message.from_user.id, text)
            if result:
                msg, keyboard = result
                if keyboard == "cancel":
                    await message.answer(msg, reply_markup=cancel_markup())
                else:
                    await message.answer(msg, reply_markup=to_inline_markup(keyboard))
                return

            if self.dispatcher.get_pending("telegram", message.from_user.id):
                await message.answer(
                    "Введите запрошенные данные или нажмите ❌ Отмена",
                    reply_markup=cancel_markup(),
                )
                return

            await message.answer(
                "Используйте /start, /terminal, /monitor или кнопки меню.",
                reply_markup=to_inline_markup(kb.main_menu()),
            )

    async def run(self) -> None:
        logger.info("Telegram бот запущен")
        await self.dp.start_polling(self.bot)
