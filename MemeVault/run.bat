@echo off
title MemeVault
cd /d "%~dp0"
if not exist .venv (
  echo Run install.bat first.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
rem keep yt-dlp fresh (YouTube changes often) - silent, skipped if offline
python -m pip install -U -q --disable-pip-version-check "yt-dlp[default]" >nul 2>&1
python memevault.py serve
pause
