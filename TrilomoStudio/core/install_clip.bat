@echo off
title MemeVault - optional visual search (CLIP)
cd /d "%~dp0"
call .venv\Scripts\activate.bat
echo Installing PyTorch with CUDA (about 2.5 GB)...
pip install torch --index-url https://download.pytorch.org/whl/cu124
pip install -r requirements_clip.txt
python memevault.py enable-clip
echo [OK] Visual search enabled. Restart run.bat
pause
