@echo off
chcp 65001 >nul
title Mascot Studio - install
cd /d "%~dp0"
set "NLTK_ALLOW_PROXIED_URLOPEN=1"
echo ============================================
echo   Mascot Studio - one-click install
echo   (downloads ~1 GB once: Python, PyTorch, speech model)
echo   Safe to run again: finished steps are skipped.
echo ============================================

where uv >nul 2>nul
if errorlevel 1 (
  if not exist "%USERPROFILE%\.local\bin\uv.exe" (
    echo [1/4] installing uv ...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  )
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)

if exist .venv\Scripts\python.exe (
  echo [2/4] Python environment already exists - kept
) else (
  echo [2/4] creating Python 3.11 environment ...
  uv venv --python 3.11 .venv
  if errorlevel 1 goto fail
)

echo [3/4] installing packages ...
uv pip install --python .venv\Scripts\python.exe --index-url https://download.pytorch.org/whl/cpu torch torchaudio
if errorlevel 1 goto fail
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
if errorlevel 1 goto fail

echo [4/4] speech model + dictionaries ...
.venv\Scripts\python.exe setup_models.py
if errorlevel 1 goto fail

echo.
echo DONE.
echo   After Effects panel:  run  INSTALL_AE_PANEL.bat  (once)
echo   Stand-alone tool:     "Mascot LipSync.bat"
pause
exit /b 0

:fail
echo.
echo INSTALL FAILED - send a screenshot of this window.
pause
exit /b 1
