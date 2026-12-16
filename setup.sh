#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
command -v ffmpeg >/dev/null || echo "!! Установи ffmpeg (brew install ffmpeg / sudo apt install ffmpeg)"
command -v deno >/dev/null || echo "!! Желательно поставить Deno для YouTube: https://deno.com (curl -fsSL https://deno.land/install.sh | sh)"
python3 -m venv .venv
. .venv/bin/activate
pip install -U pip
pip install -U -r requirements.txt
[ -f .env ] || cp .env.example .env
echo "Готово. Запуск: ./run.sh 'https://youtu.be/...'"
