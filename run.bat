@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%~dp0.venv\Scripts\python.exe"
if not exist "%PY%" (
  echo Сначала запусти setup.bat в ЭТОЙ папке: %~dp0
  pause
  exit /b 1
)

rem проверяем, что библиотеки на месте; если нет — доустанавливаем
"%PY%" -c "import numpy, cv2, requests, yt_dlp, faster_whisper, edge_tts, PIL, piper" 2>nul
if errorlevel 1 (
  echo Не хватает библиотек - доустанавливаю...
  "%PY%" -m pip install -r requirements.txt --retries 1 --timeout 20
  if errorlevel 1 (
    set "HTTP_PROXY="
    set "HTTPS_PROXY="
    set "NO_PROXY=*"
    "%PY%" -m pip install -r requirements.txt --timeout 30
  )
)

set "URL="
set /p "URL=Ссылка на YouTube или путь к файлу: "
if "%URL%"=="" exit /b 0
set "N="
set /p "N=Сколько роликов [5]: "
if "%N%"=="" set "N=5"
set "STYLE="
set /p "STYLE=Стиль субтитров bold/neon/karaoke/single [bold]: "
if "%STYLE%"=="" set "STYLE=bold"
"%PY%" -m shortsmaker "%URL%" -n %N% --style %STYLE% %*
echo.
if exist "%~dp0output" start "" "%~dp0output"
pause
