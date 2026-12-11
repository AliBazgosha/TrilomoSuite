@echo off
rem Trilomo Studio - one window for the whole video (MemeVault + Mascot Studio + VoiceStudio + Adobe)
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo First run: installing Trilomo Studio ...
  call INSTALL_TRILOMO.bat
  if not exist .venv\Scripts\pythonw.exe exit /b 1
)
start "" .venv\Scripts\pythonw.exe trilomo.py %*
