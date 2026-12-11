@echo off
chcp 65001 >nul
title Trilomo Suite - install everything
cd /d "%~dp0"
echo ============================================================
echo   Trilomo Suite - one-time install
echo   1) MascotStudio  (Lumo drawings + lip-sync engine)
echo   2) TrilomoStudio (the main app, all cores connected)
echo ============================================================
echo.
if not exist "MascotStudio\INSTALL.bat" goto broken
if not exist "TrilomoStudio\INSTALL_TRILOMO.bat" goto broken

echo [1/2] MascotStudio ...
call "MascotStudio\INSTALL.bat"

echo.
echo [2/2] TrilomoStudio ...
call "TrilomoStudio\INSTALL_TRILOMO.bat"

echo.
echo DONE. Start the app with  TrilomoStudio\Trilomo.bat
pause
exit /b 0

:broken
echo The folders MascotStudio / TrilomoStudio are missing - clone the whole repository again.
pause
exit /b 1
