@echo off
chcp 65001 >nul
setlocal EnableExtensions EnableDelayedExpansion
rem Trilomo Studio - install from the zip (the Setup.exe does the same steps with a wizard).
rem  1. finds Python 3.12 / 3.13 / 3.11 (or installs Python 3.12 just for you, silently)
rem  2. makes Trilomo's own .venv and installs pywebview, Pillow, ffmpeg (offline if installer\wheels is there)
rem  3. installs Microsoft WebView2 only if it is missing
rem  4. desktop + Start menu shortcut, remembers the install
rem  5. optional: creates the .venv of MemeVault / Mascot Studio if they have none. Their settings, keys, library
rem     and mascots are never touched.
cd /d "%~dp0"
title Trilomo Studio - install
set "PY="
call :findpy
if not defined PY (
  echo [1/5] Python not found - installing Python 3.12 for this user ^(about 1 minute^) ...
  set "PYSETUP=%TEMP%\python-3.12.10-amd64.exe"
  if exist "installer\_cache\python-3.12.10-amd64.exe" set "PYSETUP=installer\_cache\python-3.12.10-amd64.exe"
  if not exist "!PYSETUP!" curl -L --fail -s -o "!PYSETUP!" https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe
  if not exist "!PYSETUP!" (echo [x] Could not download Python. Install Python 3.12 from python.org and run this again. & pause & exit /b 1)
  "!PYSETUP!" /quiet InstallAllUsers=0 PrependPath=0 Include_test=0 Include_doc=0 Include_launcher=0 Shortcuts=0 AssociateFiles=0
  call :findpy
)
if not defined PY (echo [x] Python could not be installed. Install Python 3.12 from python.org and run this again. & pause & exit /b 1)
echo [1/5] Python: !PY!
set "BASEPY="
for /f "delims=" %%B in ('!PY! -c "import sys; print(sys.executable)"') do set "BASEPY=%%B"

echo [2/5] Trilomo's own .venv ...
if not exist .venv\Scripts\python.exe (
  if exist "!PY!" ("!PY!" -m venv .venv) else (!PY! -m venv .venv)
)
if not exist .venv\Scripts\python.exe (echo [x] could not create .venv & pause & exit /b 1)
set "FL="
if exist installer\wheels set "FL=--find-links installer\wheels"
.venv\Scripts\python.exe -m pip install --no-index !FL! -r requirements.txt --disable-pip-version-check -q >nul 2>nul
if errorlevel 1 (
  .venv\Scripts\python.exe -m pip install --upgrade pip --disable-pip-version-check -q
  .venv\Scripts\python.exe -m pip install !FL! -r requirements.txt --disable-pip-version-check --timeout 60 --retries 8
  if errorlevel 1 (
    echo.
    echo [x] pip failed. Check the internet / VPN and run INSTALL_TRILOMO.bat again.
    echo     Trilomo still works without it, but opens in an Edge app window instead of its own window.
  )
)

echo [3/5] WebView2 ...
set "WV="
for %%K in ("HKLM\SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}" "HKCU\Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}") do (
  reg query %%K /v pv >nul 2>nul && set "WV=1"
)
if defined WV (echo       already installed) else (
  set "WVS=%TEMP%\MicrosoftEdgeWebview2Setup.exe"
  if exist installer\MicrosoftEdgeWebview2Setup.exe set "WVS=installer\MicrosoftEdgeWebview2Setup.exe"
  if not exist "!WVS!" curl -L --fail -s -o "!WVS!" "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
  if exist "!WVS!" ("!WVS!" /silent /install) else (echo       [x] download failed - https://go.microsoft.com/fwlink/p/?LinkId=2124703)
)

echo [4/5] Shortcuts ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$w=New-Object -ComObject WScript.Shell; foreach($d in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){ $s=$w.CreateShortcut($d+'\Trilomo Studio.lnk'); $s.TargetPath='%~dp0.venv\Scripts\pythonw.exe'; $s.Arguments='\"%~dp0trilomo.py\"'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0web\trilomo.ico'; $s.Save() }" >nul 2>nul

echo [5/5] Heavy parts and Lumo ...
set "ENGARGS="
choice /c YN /t 20 /d Y /m "      Install the heavy parts now (Whisper, image robot; internet, a few minutes)? Y/N"
if not errorlevel 2 set "ENGARGS=--setup-engines --base-python "!BASEPY!""
choice /c YN /t 20 /d N /m "      Also install the Lumo render engine (torch, about 1 GB)? Y/N"
if not errorlevel 2 set "ENGARGS=--setup-engines --lumo --base-python "!BASEPY!""
.venv\Scripts\python.exe -u trilomo.py --post-install --by zip !ENGARGS!
echo.
echo   After Effects panel "Trilomo Lumo": Trilomo ^> Settings ^> Lumo ^> Install the After Effects panel
echo   (or run lumo\INSTALL_AE_PANEL.bat).
echo.
echo Done. Start with the "Trilomo Studio" icon (desktop / Start menu) or Trilomo.bat.
echo Updates later: drop the new zip on Trilomo (Settings ^> Version and update).
pause
exit /b 0

:findpy
for %%V in (3.12 3.13 3.11) do (py -%%V -c "import sys" >nul 2>nul && (set "PY=py -%%V" & exit /b 0))
for %%P in ("%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" "%LOCALAPPDATA%\Programs\Python\Python311\python.exe") do if exist "%%~P" (set "PY=%%~P" & exit /b 0)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul && (set "PY=python" & exit /b 0)
exit /b 1
