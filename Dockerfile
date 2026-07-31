FROM python:3.12-slim-bookworm

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 bot \
    && useradd --uid 1000 --gid bot --create-home --shell /usr/sbin/nologin bot

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY config.py main.py ./
COPY bot/ bot/
COPY proxmox/ proxmox/

RUN mkdir -p /app/data \
    && chown -R bot:bot /app

USER bot

# Заметки на контейнерах (data/notes.json) — смонтируйте volume в Dokploy
VOLUME ["/app/data"]

CMD ["python", "-u", "main.py"]
