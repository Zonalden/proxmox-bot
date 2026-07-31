# Proxmox Bot (VK + Telegram)

Управление **Proxmox VE** через VK и Telegram: ВМ/CT, создание гостей, терминал, live-мониторинг, заметки, сеть (IP/порты).

---

## Environment Variables (GitHub / Dokploy)

### Общие (Proxmox) — нужны всегда

| Variable | Пример | Описание |
|----------|--------|----------|
| `PROXMOX_HOST` | `192.168.1.100` | IP Proxmox, доступный из контейнера |
| `PROXMOX_PORT` | `8006` | Порт API |
| `PROXMOX_USER` | `root@pam` | Пользователь |
| `PROXMOX_TOKEN_NAME` | `proxmoxbot` | Имя API-токена |
| `PROXMOX_TOKEN_VALUE` | `uuid...` | Значение токена |
| `PROXMOX_VERIFY_SSL` | `false` | Self-signed сертификат |

### VK — только если `ENABLE_VK=true`

| Variable | Обязательно | Пример | Описание |
|----------|-------------|--------|----------|
| `ENABLE_VK` | да | `true` | Включить VK-бота |
| `VK_GROUP_TOKEN` | да | `vk1.a...` | Ключ доступа сообщества |
| `VK_GROUP_ID` | да | `123456789` | ID группы |
| `ALLOWED_VK_USERS` | рекомендуется | `12345678` | VK user_id через запятую |

> **VK работает без прокси** — не задавайте прокси-переменные для VK.

### Telegram — только если `ENABLE_TELEGRAM=true`

| Variable | Обязательно | Пример | Описание |
|----------|-------------|--------|----------|
| `ENABLE_TELEGRAM` | да | `true` | Включить Telegram-бота |
| `TELEGRAM_BOT_TOKEN` | да | `123:ABC...` | Токен от @BotFather |
| `ALLOWED_TELEGRAM_USERS` | рекомендуется | `987654321` | Telegram user_id через запятую |
| `TELEGRAM_PROXY` | нет | `socks5://host:1080` | HTTP/SOCKS5 прокси **только для TG** |
| `TELEGRAM_PROXY` | нет | `tg://proxy?server=...&secret=...` | MTProto прокси |
| `TELEGRAM_MTPROXY_SOCKS` | при tg:// | `socks5://mtg:1080` | SOCKS5 от сервиса mtg |
| `MTPROXY_SECRET` | при docker mtg | `eea7ad19...` | Secret для mtg контейнера |

### Примеры конфигурации

**Только VK:**
```env
ENABLE_VK=true
ENABLE_TELEGRAM=false
VK_GROUP_TOKEN=...
VK_GROUP_ID=...
ALLOWED_VK_USERS=...
PROXMOX_HOST=...
PROXMOX_USER=root@pam
PROXMOX_TOKEN_VALUE=...
```

**Только Telegram:**
```env
ENABLE_VK=false
ENABLE_TELEGRAM=true
TELEGRAM_BOT_TOKEN=...
ALLOWED_TELEGRAM_USERS=...
TELEGRAM_PROXY=socks5://proxy:1080
PROXMOX_HOST=...
PROXMOX_TOKEN_VALUE=...
```

**Оба + MTProto для Telegram:**
```env
ENABLE_VK=true
ENABLE_TELEGRAM=true
VK_GROUP_TOKEN=...
VK_GROUP_ID=...
ALLOWED_VK_USERS=...
TELEGRAM_BOT_TOKEN=...
ALLOWED_TELEGRAM_USERS=...
TELEGRAM_PROXY=tg://proxy?server=quick.proxytg.space&port=443&secret=eea7ad19b7d0642dbcfdc375b86f822c1364726976652e676f6f676c652e636f6d
TELEGRAM_MTPROXY_SOCKS=socks5://mtg:1080
MTPROXY_SECRET=eea7ad19b7d0642dbcfdc375b86f822c1364726976652e676f6f676c652e636f6d
PROXMOX_HOST=...
PROXMOX_TOKEN_VALUE=...
```

---

## Локальный запуск

```bash
cd ~/Desktop/vk-proxmox
cp .env.example .env
./scripts/run-local.sh
```

Docker:
```bash
docker compose --profile default up -d --build
```

С MTProto:
```bash
docker compose --profile with-mtproto up -d --build
```

---

## Dokploy

Бот **не открывает HTTP-порт** — это фоновый worker (long polling VK/Telegram). В Dokploy создаётся как Docker-приложение без домена.

### 1. Подготовка Proxmox

1. Proxmox → **Datacenter → Permissions → API Tokens → Add**
2. User: `root@pam` (или отдельный пользователь с правами)
3. Скопируйте **Token ID** и **Secret**
4. Убедитесь, что сервер Dokploy видит Proxmox по сети (LAN IP, не `localhost`)

### 2. Создание приложения в Dokploy

1. **Projects** → New Project → `proxmox-bot`
2. **Create Service** → **Application**
3. **Source**:
   - **Git** — подключите репозиторий с проектом, ветка `main`
   - или **Docker** — загрузите архив / укажите путь к файлам
4. **Build**:
   - Build Type: **Dockerfile**
   - Dockerfile path: `Dockerfile`
   - Context: `.` (корень репозитория)
5. **Deploy settings**:
   - **Port**: не указывайте / отключите (бот без веб-сервера)
   - **Restart Policy**: `always`
6. **Volumes** (важно для заметок):
   - Mount path: `/app/data`
   - Volume name: `proxmox-bot-data` (persistent)
7. **Environment** — добавьте переменные из таблиц выше (см. `.env.example`)

Минимальный набор:

```env
ENABLE_VK=true
ENABLE_TELEGRAM=false
VK_GROUP_TOKEN=vk1.a...
VK_GROUP_ID=123456789
ALLOWED_VK_USERS=12345678
PROXMOX_HOST=192.168.1.100
PROXMOX_PORT=8006
PROXMOX_USER=root@pam
PROXMOX_TOKEN_NAME=proxmoxbot
PROXMOX_TOKEN_VALUE=xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
PROXMOX_VERIFY_SSL=false
```

### 3. Deploy

1. Нажмите **Deploy**
2. Откройте **Logs** — должно появиться `Запуск: VK` или `Запуск: VK + Telegram`
3. В VK/Telegram отправьте `/start`

### 4. Telegram через прокси (если сервер в РФ)

Если Telegram API недоступен с сервера Dokploy:

```env
TELEGRAM_PROXY=socks5://your-proxy:1080
```

Для MTProto (`tg://`) нужен отдельный контейнер **mtg** (см. `docker-compose.yml`, profile `with-mtproto`). В Dokploy проще поднять второй сервис **mtg** в том же проекте и указать:

```env
TELEGRAM_PROXY=tg://proxy?server=...&port=443&secret=...
TELEGRAM_MTPROXY_SOCKS=socks5://mtg:1080
```

Имя хоста `mtg` — если сервис в одной Docker-сети Dokploy.

### 5. Частые проблемы

| Проблема | Решение |
|----------|---------|
| `Connection refused` к Proxmox | `PROXMOX_HOST` = LAN IP, порт 8006 открыт с сервера Dokploy |
| SSL ошибка | `PROXMOX_VERIFY_SSL=false` |
| VK не отвечает | Long Poll включён в настройках сообщества, токен верный |
| Telegram не отвечает | Проверьте прокси, токен @BotFather |
| Заметки пропали после redeploy | Смонтируйте volume `/app/data` |
| `Ошибка конфигурации` | В логах смотрите какая env не задана |

### 6. Обновление

После push в Git: **Redeploy** в Dokploy (или включите Auto Deploy по webhook).

---

## Команды

| Команда | VK | Telegram |
|---------|-----|----------|
| Меню | `/start` | `/start` |
| Терминал | `/terminal` | `/terminal` |
| Live-монитор | `/monitor` | `/monitor` |
| Выход | `/exit` | `/exit` |

### Live Monitor

- `/monitor` → выбор кластера или ноды
- Автообновление каждые 5 сек при изменениях
- Кнопки: **Старт все**, **Стоп все**, **Shutdown все**
- **Стоп монитор** — выключить отслеживание

### Терминал

- `/terminal` → выбор ноды/LXC/QEMU
- Команды текстом → вывод терминала
- Кнопки Proxmox снизу

### Создание ВМ и CT

- Главное меню → **➕ Создать** или кнопки **➕ CT** / **➕ ВМ** на ноде
- **CT**: выбор шаблона OS → hostname → root-пароль → автозапуск
- **ВМ**: имя → создание с диском на первом доступном хранилище

### Карточка гостя (как в Proxmox UI)

- Статус, HA, узел, CPU %, RAM %, память хоста, размер диска
- **🌐 Сеть** — IP (config, interfaces, guest-agent) и порты firewall
- **📝 Заметки** — текст «что сделать» хранится в `data/notes.json`

---

## Структура

```
vk-proxmox/
├── main.py
├── bot/
│   ├── dispatcher.py
│   ├── live_monitor.py
│   ├── vk_bot.py
│   └── telegram_bot.py
└── proxmox/client.py
```
# proxmox-bot
