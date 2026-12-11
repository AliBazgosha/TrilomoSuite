@echo off
title MemeVault - install
cd /d "%~dp0"
echo.
echo === MemeVault installer ===
where python >nul 2>nul
if errorlevel 1 (
  echo [X] Python not found. Install Python 3.11 or 3.12 from https://www.python.org/downloads/
  echo     IMPORTANT: tick "Add python.exe to PATH" during install, then run this file again.
  pause
  exit /b 1
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [!] ffmpeg not found - installing with winget...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
  echo [!] Close this window and run install.bat again so ffmpeg is on PATH.
  pause
  exit /b 1
)
if not exist .venv (
  echo Creating virtual environment...
  python -m venv .venv
)
call .venv\Scripts\activate.bat
python -m pip install -U pip
pip install -r requirements.txt
if errorlevel 1 (
  echo [X] pip install failed - see messages above.
  pause
  exit /b 1
)
echo.
echo [OK] Installed. Now double-click run.bat
echo      First start downloads the Whisper model once (about 1.6 GB).
pause
