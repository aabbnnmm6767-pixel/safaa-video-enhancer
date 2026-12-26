@echo off
chcp 65001 >nul
cd /d "%~dp0"

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [خطأ] FFmpeg غير مثبت. ثبّت FFmpeg وأضفه إلى PATH ثم أعد التشغيل.
  pause
  exit /b 1
)

if not exist ".venv" (
  python -m venv .venv
  .venv\Scripts\pip install -r requirements.txt
)

echo ========================================
echo   صفاء — محسن جودة وإطارات الفيديو
echo   على الكمبيوتر: http://localhost:8000
echo   على الآيفون: افتح IPv4 الخاص بالكمبيوتر متبوعاً بـ :8000
echo ========================================

.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
