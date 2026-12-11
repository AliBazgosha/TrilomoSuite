@echo off
rem Trilomo Studio - debug start (shows the console and every log line)
cd /d "%~dp0"
.venv\Scripts\python.exe -u trilomo.py %*
pause
