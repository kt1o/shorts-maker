@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Сначала запусти setup.bat в этой папке: %~dp0
  pause
  exit /b 1
)

"%PY%" -c "import numpy, cv2, requests, yt_dlp, faster_whisper, edge_tts, PIL, piper" 2>nul
if errorlevel 1 (
  echo Доустанавливаю библиотеки...
  "%PY%" -m pip install -r requirements.txt --retries 1 --timeout 20
  if errorlevel 1 (
    set "HTTP_PROXY="
    set "HTTPS_PROXY="
    set "NO_PROXY=*"
    "%PY%" -m pip install -r requirements.txt --timeout 30
  )
)

rem окно приложения (pywebview); если не ставится — откроется окно Edge, это тоже нормально
"%PY%" -c "import webview" 2>nul
if errorlevel 1 if not exist ".nowebview" (
  echo Ставлю модуль окна...
  "%PY%" -m pip install pywebview --retries 1 --timeout 20 || echo.> ".nowebview"
)

rem проверка, что приложение запускается; если нет — показываем ошибку в Блокноте
"%PY%" -c "import shortsmaker.app" 2> "app_error.txt"
if errorlevel 1 (
  start "" notepad "app_error.txt"
  exit /b 1
)
del "app_error.txt" 2>nul

start "" "%~dp0.venv\Scripts\pythonw.exe" -m shortsmaker.app
