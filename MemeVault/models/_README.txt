Whisper models (speech-to-text) - MemeVault v11.4
==================================================
MemeVault downloads the model by itself (huggingface.co -> hf-mirror.com, using the proxy from Settings,
broken downloads continue). If your internet keeps cutting the download, download the files yourself
(browser / IDM / VPN) and put them here, then press "Rescan folders" in MemeVault.

GPU (RTX)  ->  folder:  models\large-v3-turbo\      (~1.6 GB)
  https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main/config.json
  https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main/model.bin
  https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main/preprocessor_config.json
  https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main/tokenizer.json
  https://huggingface.co/mobiuslabsgmbh/faster-whisper-large-v3-turbo/resolve/main/vocabulary.json

CPU fallback ->  folder:  models\small\             (~490 MB)
  https://huggingface.co/Systran/faster-whisper-small/resolve/main/config.json
  https://huggingface.co/Systran/faster-whisper-small/resolve/main/model.bin
  https://huggingface.co/Systran/faster-whisper-small/resolve/main/tokenizer.json
  https://huggingface.co/Systran/faster-whisper-small/resolve/main/vocabulary.txt

If huggingface.co does not open: replace  https://huggingface.co/  with  https://hf-mirror.com/  in the links.
Sizes to check: large-v3-turbo model.bin = 1,617,884,929 bytes ; small model.bin = 483,546,902 bytes.
