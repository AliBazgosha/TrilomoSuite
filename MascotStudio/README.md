# Mascot Studio

Lip-sync + expression animation tool for the Lumo mascot: a Windows desktop app and an
After Effects panel that animate a cartoon mascot's mouth, face and hands from a voice-over.

Persian documentation (features, workflow, all options): [README_FA.md](README_FA.md)

## Requirements

- Windows 10/11
- Internet access once, during install (~1 GB: Python 3.11, PyTorch CPU, speech model)
- Adobe After Effects (only for the AE panel)

## Install (one time)

1. Clone or download this repository, e.g. `git clone <this-repo-url>`.
2. Double-click `INSTALL.bat`.
   It creates `.venv`, installs the packages and downloads the speech model
   (`wav2vec2_fairseq_base_ls960_asr_ls960.pth`, 378 MB) into `models/`.
   Safe to run again: finished steps are skipped.
3. Optional, for After Effects: double-click `INSTALL_AE_PANEL.bat`.

## Run

- Stand-alone tool: `Mascot LipSync.bat`
- Studio app (works live with the AE panel): `Mascot Studio App.bat`

Command line:

```
.venv\Scripts\python.exe mascot_app.py --audio voice.wav --script script.txt --out out_folder
```

## What is not in the repository

These are large or machine-specific and are recreated locally:

- `.venv/` - created by `INSTALL.bat`
- `models/` - the 378 MB speech model, downloaded by `setup_models.py`
- `projects/` - your rendered output
- `MascotStudio_v1.0.1/` - an older packaged snapshot of the same source

Everything else needed to run (code, `assets/`, `assets_photo/`, `nltk_data/`, `ui/`, AE panel) is included.
