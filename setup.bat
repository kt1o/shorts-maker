@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo === Установка shorts-maker ===

where python >nul 2>nul
if errorlevel 1 goto nopython

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo Ставлю ffmpeg...
  winget install -e --id Gyan.FFmpeg --source winget --accept-source-agreements --accept-package-agreements
)

where deno >nul 2>nul
if errorlevel 1 (
  echo Ставлю Deno - он нужен yt-dlp для YouTube...
  winget install -e --id DenoLand.Deno --source winget --accept-source-agreements --accept-package-agreements
)

if not exist .venv python -m venv .venv
call .venv\Scripts\activate.bat

echo Ставлю библиотеки Python...
pip install -U -r requirements.txt --retries 1 --timeout 20
if errorlevel 1 goto noproxy
goto done

:noproxy
echo.
echo Через прокси/VPN не вышло - пробую напрямую, мимо прокси...
set "HTTP_PROXY="
set "HTTPS_PROXY="
set "ALL_PROXY="
set "NO_PROXY=*"
pip install -U -r requirements.txt --timeout 30
if errorlevel 1 goto pipfail

:done
if not exist .env copy .env.example .env >nul

echo Ставлю модуль окна приложения...
pip install -U pywebview --timeout 30
if errorlevel 1 echo.> .nowebview

echo Создаю ярлык на рабочем столе...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Shorts Maker.lnk')); $s.TargetPath='%~dp0app.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0shortsmaker\ui\app.ico'; $s.WindowStyle=7; $s.Description='Shorts Maker'; $s.Save()"

echo.
echo Готово! На рабочем столе появился ярлык "Shorts Maker".
echo Если ffmpeg или Deno только что установились - перезагрузи компьютер или перезайди в Windows.
pause
exit /b 0

:pipfail
echo.
echo Не получилось скачать библиотеки ни через прокси, ни напрямую.
echo Включи VPN (или выключи его полностью вместе с системным прокси) и запусти setup.bat ещё раз.
pause
exit /b 1

:nopython
echo Не найден Python. Скачай Python 3.10+ с python.org и при установке отметь "Add python.exe to PATH".
pause
exit /b 1
