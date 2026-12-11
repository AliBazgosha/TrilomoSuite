# Trilomo Studio

One window for the whole video pipeline: **MemeVault + Mascot Studio (Lumo) + VoiceStudio + Adobe**.

Persian documentation (features, workflow, every option): [README_fa.md](README_fa.md)

## Requirements

- Windows 10/11
- Internet access during install (Python packages, WebView2, optional Whisper / Lumo engines)
- Adobe After Effects (only for the AE panel)

## Install (one time)

1. Clone or download this repository.
2. Double-click `INSTALL_TRILOMO.bat`.
   It finds or installs Python, creates `.venv`, installs the packages, installs WebView2 if
   missing, creates shortcuts, and asks whether to add the heavy engines (Whisper, Lumo/torch).
3. Optional, for After Effects: `lumo\INSTALL_AE_PANEL.bat` (or Trilomo > Settings > Lumo).

`Trilomo.bat` runs the installer automatically on first start.

## Run

- `Trilomo.bat` (or the "Trilomo Studio" desktop / Start menu shortcut)
- Debug console: `Trilomo (debug).bat`

## Folders Trilomo can use if they exist

Trilomo runs standalone: the content core is built in (`core/`) and the Lumo render engine is
in `lumo/`. If an older `MemeVault` or `MascotStudio` folder is present, Trilomo detects it and
reuses its models, library and mascot drawings. Set the paths in Settings, or leave them empty
for auto-detection.

The mascot drawings, faces and the lip-sync engine live in the separate **MascotStudio**
repository (`https://github.com/AliBazgosha/MascotStudio`). For the full Lumo experience clone
both side by side and Trilomo finds it automatically:

```
Projects\
  MascotStudio\      <- https://github.com/AliBazgosha/MascotStudio
  TrilomoStudio\     <- this repository
```

Without that folder Trilomo still runs; Lumo then uses `TrilomoData\lumo\res` and you can point
Settings > Lumo at any folder that contains an `assets` folder.

## What is not in the repository

These are large, machine-specific or personal and are created locally:

- `.venv/` - created by `INSTALL_TRILOMO.bat`
- `TrilomoData/` - projects, episodes, downloaded models, browser profiles, caches
- `config.json` - your settings with absolute paths (a clean `config.example.json` is included;
  Trilomo writes `config.json` on first run)
- `backups/`, `logs/`, `tmp*/`
- `installer/wheels/` - offline pip wheels; without them the installer downloads the same
  packages from the internet

Everything else needed to run (code, `core/`, `lumo/`, `web/`, `adobe/`, `tools/`, `assets/`,
installer scripts) is included.
