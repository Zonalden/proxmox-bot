from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlparse


@dataclass(frozen=True)
class ProxyConfig:
    scheme: str
    host: str
    port: int
    username: str | None = None
    password: str | None = None
    secret: str | None = None

    @property
    def is_mtproto(self) -> bool:
        return self.scheme == "mtproto"

    @property
    def aiohttp_proxy(self) -> str | None:
        if self.is_mtproto:
            return None
        auth = ""
        if self.username:
            auth = f"{self.username}:{self.password or ''}@"
        return f"{self.scheme}://{auth}{self.host}:{self.port}"

    @property
    def mtproto_socks_url(self) -> str | None:
        if not self.is_mtproto:
            return None
        return f"socks5://{self.host}:{self.port}"


def parse_proxy_url(raw: str | None) -> ProxyConfig | None:
    if not raw or not raw.strip():
        return None

    raw = raw.strip()

    if raw.startswith("tg://"):
        parsed = urlparse(raw)
        params = parse_qs(parsed.query)
        server = params.get("server", [""])[0]
        port = int(params.get("port", ["443"])[0])
        secret = params.get("secret", [""])[0]
        if not server or not secret:
            raise ValueError("Некорректный tg://proxy URL: нужны server и secret")
        return ProxyConfig(scheme="mtproto", host=server, port=port, secret=secret)

    if "://" not in raw:
        raise ValueError(f"Некорректный прокси URL: {raw}")

    parsed = urlparse(raw)
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https", "socks5", "socks5h", "socks4"):
        raise ValueError(f"Неподдерживаемый тип прокси: {scheme}")

    if not parsed.hostname:
        raise ValueError(f"Не указан host в прокси: {raw}")

    port = parsed.port or (1080 if "socks" in scheme else 8080)
    return ProxyConfig(
        scheme=scheme,
        host=parsed.hostname,
        port=port,
        username=unquote(parsed.username) if parsed.username else None,
        password=unquote(parsed.password) if parsed.password else None,
    )


def resolve_telegram_proxy(
    proxy_url: str | None,
    mtproto_socks_url: str | None,
) -> str | None:
    cfg = parse_proxy_url(proxy_url) if proxy_url else None
    if not cfg:
        return mtproto_socks_url

    if cfg.is_mtproto:
        if mtproto_socks_url:
            return mtproto_socks_url
        raise ValueError(
            "Указан tg:// MTProto прокси. Задайте TELEGRAM_MTPROXY_SOCKS=socks5://mtg:1080 "
            "или поднимите сервис mtg в docker-compose."
        )

    return cfg.aiohttp_proxy
