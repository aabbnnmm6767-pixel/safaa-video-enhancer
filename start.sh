#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "خطأ: FFmpeg غير مثبت. ثبّته أولًا ثم أعد التشغيل."
  exit 1
fi

if [ ! -d ".venv" ]; then
  python3 -m venv .venv
  .venv/bin/pip install -r requirements.txt
fi

HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8000}"

echo "========================================"
echo "  صفاء — محسن جودة وإطارات الفيديو"
echo "  PC:     http://localhost:${PORT}"
echo "  iPhone: افتح عنوان IP لجهازك على نفس الشبكة متبوعًا بـ :${PORT}"
echo "========================================"

exec .venv/bin/uvicorn app.main:app --host "$HOST" --port "$PORT"
