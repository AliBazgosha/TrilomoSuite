@echo off
rem Mascot Studio 1.8 - the Studio app (a separate window that works live with the After Effects panel)
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (echo Run INSTALL.bat first & pause & exit /b 1)
start "" .venv\Scripts\pythonw.exe studio\studio_server.py --open
