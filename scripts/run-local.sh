#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

if [[ ! -f .env ]]; then
  echo "Создайте .env из .env.example:"
  echo "  cp .env.example .env"
  exit 1
fi

if [[ ! -d venv ]]; then
  python3 -m venv venv
fi

source venv/bin/activate
pip install -q -r requirements.txt

echo "Запуск бота локально..."
python main.py
