@echo off
title Trilomo Lumo - install the After Effects panel
cd /d "%~dp0"
rem  Finds After Effects on any drive. You can also drag your After Effects folder onto this file.
if not exist "%~dp0AE\install_panel.ps1" (
  echo   AE\install_panel.ps1 is missing - update Trilomo again.
  pause
  exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0AE\install_panel.ps1" %*
