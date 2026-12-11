@echo off
title Mascot Studio - install the After Effects panel
cd /d "%~dp0"
rem  Auto-detects After Effects on any drive (C:, D:, F: ...), also "Program Files (x86)".
rem  You can also drag your After Effects folder onto this file, or run:
rem     INSTALL_AE_PANEL.bat "F:\Program Files (x86)\Adobe After Effects 2027\Support Files"
if not exist "%~dp0AE\install_panel.ps1" (
  echo   AE\install_panel.ps1 is missing - extract the whole zip again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0AE\install_panel.ps1" %*
