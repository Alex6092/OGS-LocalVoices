# Programs and models downloaded by the installer

This repository does not contain them. `Install.bat` downloads them from their official sites, in the versions below.

| Name | Version | From | License |
|---|---|---|---|
| Qwen3-TTS 1.7B CustomVoice, VoiceDesign and Base | see `app/download.py` | huggingface.co/Qwen | Apache 2.0 |
| [faster-qwen3-tts](https://github.com/andimarafioti/faster-qwen3-tts) | 0.5.4 | pypi.org | MIT |
| qwen-tts-hf, the Qwen3-TTS program for recent components | 0.1.1.post1 | pypi.org | Apache 2.0 |
| PyTorch and torchaudio, with the NVIDIA CUDA libraries | 2.8.0, CUDA 12.8 | download.pytorch.org | BSD 3-Clause, and the NVIDIA CUDA license |
| Python | 3.12 | github.com/astral-sh/python-build-standalone, or its copy on releases.astral.sh | Python Software Foundation License |
| uv | 0.11.14 | github.com/astral-sh/uv | Apache 2.0 or MIT |
| Other Python packages | see `app/requirements.txt`, each file is checked | pypi.org | Mostly MIT, BSD and Apache 2.0 |

After the installation, the license of each Python package is in its `.dist-info` folder, in `runtime/packages`.
