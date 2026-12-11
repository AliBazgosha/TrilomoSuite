# Trilomo Suite

One download with the whole pipeline, so a fresh clone runs without hunting for folders:

| Folder | What it is |
| --- | --- |
| `TrilomoStudio/` | The main app: MemeVault + Mascot Studio (Lumo) + VoiceStudio + Adobe in one window |
| `MascotStudio/` | The Lumo mascot tool: drawings, faces, lip-sync engine, After Effects panel |
| `MemeVault/` | The content core: meme/music library, episodes, downloads, tagging |

Trilomo looks for the other two folders next to itself and connects to them automatically
(`_find()` in `trilomo.py` searches the parent folder), so keep this layout as it is.

## Requirements

- Windows 10/11
- Internet access during install and for the optional model downloads
- Adobe After Effects (only for the AE panel)

## Install

1. Clone the repository, or download it as a ZIP and extract it.
2. Double-click `INSTALL.bat` (installs MascotStudio first, then TrilomoStudio).

Or install each part on its own:

- `MascotStudio\INSTALL.bat` - creates its `.venv`, installs torch, downloads the 378 MB speech model
- `TrilomoStudio\INSTALL_TRILOMO.bat` - creates its `.venv`, installs packages, WebView2, shortcuts

## Run

- `TrilomoStudio\Trilomo.bat` - the main app (or the "Trilomo Studio" desktop shortcut)
- `MascotStudio\Mascot LipSync.bat` - the stand-alone lip-sync tool
- `MemeVault\run.bat` - MemeVault on its own

## What is not in the repository

Everything here is code and the app's own artwork. These are created locally or downloaded:

- `.venv/` in each app - created by the installers
- `MascotStudio/models/` - the 378 MB speech model, downloaded by `setup_models.py`
- `MemeVault/models/` - Whisper models, downloaded by MemeVault (see `MemeVault/models/_README.txt`)
- `MemeVault/library/`, `MemeVault/episodes/`, `MemeVault/data/` - your meme/music library,
  episodes and browser profiles. The app rebuilds `data/` and downloads/imports library items
  itself (yt-dlp, music collections, "Rescan folders").
- `TrilomoStudio/TrilomoData/` - projects, episodes, downloaded engines, caches
- `config.json` in each app - your settings and API keys; each app writes it on first run
  (`TrilomoStudio/config.example.json` shows the defaults)
- `TrilomoStudio/installer/wheels/` - offline pip wheels; without them pip downloads the same
  packages from the internet

## نکته‌ی فارسی

همه‌ی کدها و تصاویر خود برنامه داخل مخزن است. کتابخانه‌ی میم/آهنگ، اپیزودها، پروژه‌ها،
مدل‌های صوتی و تنظیمات شخصی (کلیدهای API) عمداً آپلود نشده‌اند؛ برنامه خودش آن‌ها را
می‌سازد یا دانلود می‌کند. فقط کافی است بعد از کلون `INSTALL.bat` را اجرا کنی.
