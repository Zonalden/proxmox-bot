import os
from dataclasses import dataclass

from dotenv import load_dotenv

from bot.proxy import ProxyConfig, parse_proxy_url, resolve_telegram_proxy

load_dotenv()


@dataclass(frozen=True)
class Settings:
    enable_vk: bool
    enable_telegram: bool
    vk_group_token: str | None
    vk_group_id: int | None
    telegram_bot_token: str | None
    allowed_vk_users: frozenset[int]
    allowed_telegram_users: frozenset[int]
    proxmox_host: str
    proxmox_port: int
    proxmox_user: str
    proxmox_token_name: str | None
    proxmox_token_value: str | None
    proxmox_password: str | None
    proxmox_verify_ssl: bool
    telegram_proxy: str | None
    telegram_mtproto_socks: str | None
    telegram_proxy_resolved: str | None
    mtproto_proxy: ProxyConfig | None


def _parse_users(raw: str) -> frozenset[int]:
    if not raw.strip():
        return frozenset()
    return frozenset(int(x.strip()) for x in raw.split(",") if x.strip())


def _parse_bool(raw: str | None, default: bool = False) -> bool:
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def load_settings() -> Settings:
    token_name = os.getenv("PROXMOX_TOKEN_NAME") or None
    token_value = os.getenv("PROXMOX_TOKEN_VALUE") or None
    password = os.getenv("PROXMOX_PASSWORD") or None

    if not token_value and not password:
        raise ValueError("Укажите PROXMOX_TOKEN_VALUE или PROXMOX_PASSWORD в .env")

    vk_token = os.getenv("VK_GROUP_TOKEN") or None
    tg_token = os.getenv("TELEGRAM_BOT_TOKEN") or None

    enable_vk = _parse_bool(os.getenv("ENABLE_VK"), default=bool(vk_token))
    enable_telegram = _parse_bool(os.getenv("ENABLE_TELEGRAM"), default=bool(tg_token))

    if not enable_vk and not enable_telegram:
        raise ValueError("Включите хотя бы одну платформу: ENABLE_VK или ENABLE_TELEGRAM")

    if enable_vk and not vk_token:
        raise ValueError("ENABLE_VK=true, но VK_GROUP_TOKEN не задан")

    if enable_telegram and not tg_token:
        raise ValueError("ENABLE_TELEGRAM=true, но TELEGRAM_BOT_TOKEN не задан")

    vk_group_id = int(os.environ["VK_GROUP_ID"]) if enable_vk and os.getenv("VK_GROUP_ID") else None

    allowed_legacy = _parse_users(os.getenv("ALLOWED_USERS", ""))
    allowed_vk = _parse_users(os.getenv("ALLOWED_VK_USERS", "")) or allowed_legacy
    allowed_telegram = _parse_users(os.getenv("ALLOWED_TELEGRAM_USERS", ""))

    tg_proxy_raw = os.getenv("TELEGRAM_PROXY") or None
    tg_mtproto_socks = os.getenv("TELEGRAM_MTPROXY_SOCKS") or None

    mtproto_proxy = None
    if tg_proxy_raw and tg_proxy_raw.strip().startswith("tg://"):
        mtproto_proxy = parse_proxy_url(tg_proxy_raw)

    telegram_proxy_resolved = None
    if enable_telegram and tg_proxy_raw:
        telegram_proxy_resolved = resolve_telegram_proxy(tg_proxy_raw, tg_mtproto_socks)

    return Settings(
        enable_vk=enable_vk,
        enable_telegram=enable_telegram,
        vk_group_token=vk_token,
        vk_group_id=vk_group_id,
        telegram_bot_token=tg_token,
        allowed_vk_users=allowed_vk,
        allowed_telegram_users=allowed_telegram,
        proxmox_host=os.environ["PROXMOX_HOST"],
        proxmox_port=int(os.getenv("PROXMOX_PORT", "8006")),
        proxmox_user=os.environ["PROXMOX_USER"],
        proxmox_token_name=token_name,
        proxmox_token_value=token_value,
        proxmox_password=password,
        proxmox_verify_ssl=_parse_bool(os.getenv("PROXMOX_VERIFY_SSL"), default=False),
        telegram_proxy=tg_proxy_raw,
        telegram_mtproto_socks=tg_mtproto_socks,
        telegram_proxy_resolved=telegram_proxy_resolved,
        mtproto_proxy=mtproto_proxy,
    )
