@echo off
rem Trilomo - network check: why Gemini / Google does not connect (VPN, Proxifier, DNS, IPv6 or the key)
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python.exe -u tools\netcheck.py
) else (
  py -3 -u tools\netcheck.py 2>nul || python -u tools\netcheck.py
)
echo.
pause
