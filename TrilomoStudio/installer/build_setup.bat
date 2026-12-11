@echo off
chcp 65001 >nul
rem Builds installer\Output\TrilomoSetup_<version>.exe
rem Needs: Inno Setup 6.5+ (https://jrsoftware.org/isdl.php) and Python 3.11+ on this PC. Internet only the first time:
rem   Python 3.12 installer, the WebView2 bootstrapper and the offline wheels are cached in installer\_cache.
cd /d "%~dp0"
set ISCC=
for %%P in ("%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" "%ProgramFiles%\Inno Setup 6\ISCC.exe" "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe") do if exist %%P set ISCC=%%P
if not defined ISCC (echo [!] Inno Setup 6 not found. Install it from https://jrsoftware.org/isdl.php & pause & exit /b 1)
set PY=
where py >nul 2>nul && (py -3 -c "import sys" >nul 2>nul && set PY=py -3)
if not defined PY (where python >nul 2>nul && set PY=python)
if not defined PY (echo [!] Python not found & pause & exit /b 1)
if not exist _cache mkdir _cache
if not exist _cache\wheels mkdir _cache\wheels
echo [1/5] Python 3.12 installer ...
if not exist _cache\python-3.12.10-amd64.exe curl -L --fail -o _cache\python-3.12.10-amd64.exe https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe || (echo [!] download failed & pause & exit /b 1)
echo [2/5] WebView2 bootstrapper ...
if not exist _cache\MicrosoftEdgeWebview2Setup.exe curl -L --fail -o _cache\MicrosoftEdgeWebview2Setup.exe "https://go.microsoft.com/fwlink/p/?LinkId=2124703" || (echo [!] download failed & pause & exit /b 1)
echo [3/5] offline wheels for Python 3.11 / 3.12 / 3.13 ...
%PY% -m pip wheel proxy_tools -w _cache\wheels --no-deps -q --disable-pip-version-check
for %%V in (311 312 313) do %PY% -m pip download -r ..\requirements.txt pythonnet colorama -d _cache\wheels --only-binary=:all: --platform win_amd64 --python-version %%V --find-links _cache\wheels -q --disable-pip-version-check
echo [4/5] wizard pictures ...
%PY% -m pip install pillow -q --disable-pip-version-check
%PY% make_art.py || (echo [!] make_art failed & pause & exit /b 1)
echo [*] name gate: no old product name may be visible in the app ...
%PY% ..\tests\tnames.py --static || (echo [!] old product names found in the UI - build blocked & pause & exit /b 1)
echo [5/5] compiling ...
for /f "tokens=2 delims='" %%v in ('findstr /b /c:"VERSION = " ..\trilomo.py') do set VER=%%v
%ISCC% /Qp /DAppVersion=%VER% TrilomoSetup.iss || (echo [!] compile failed & pause & exit /b 1)
echo.
echo Done: installer\Output\TrilomoSetup_%VER%.exe
pause
