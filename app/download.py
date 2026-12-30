"""Downloads the Qwen3-TTS models from their official pages, and checks every big file."""
import hashlib
import sys
from pathlib import Path

from huggingface_hub import snapshot_download

VOICE_CODEC = "836b7b357f5ea43e889936a3709af68dfe3751881acefe4ecf0dbd30ba571258"
# Folder: page, exact version, SHA-256 of the model.
MODELS = {
    "CustomVoice": ("Qwen/Qwen3-TTS-12Hz-1.7B-CustomVoice", "0c0e3051f131929182e2c023b9537f8b1c68adfe", "38b1d5971bdbd982b561cccec982669a53b0537c3cf5e9bd4778ed07bb2f5137"),
    "VoiceDesign": ("Qwen/Qwen3-TTS-12Hz-1.7B-VoiceDesign", "5ecdb67327fd37bb2e042aab12ff7391903235d3", "391e8db219f292c515297cdceeb43e4eae67cdde35fa57e79a6a8a532fca0522"),
    "Base": ("Qwen/Qwen3-TTS-12Hz-1.7B-Base", "fd4b254389122332181a7c3db7f27e918eec64e3", "38fc7fc51c5e776e840414b6fd443962e9411b9654888fd7913e4da643cb857c"),
}


def is_right(file, expected):
    if not file.is_file():
        return False
    digest = hashlib.sha256()
    with open(file, "rb") as data:
        while block := data.read(1 << 24):
            digest.update(block)
    return digest.hexdigest() == expected


def main(root, names):
    for name in names:
        page, version, model = MODELS[name]
        folder, done = Path(root) / name, Path(root) / name / ".checked"
        if done.is_file() and done.read_text().strip() == version:
            print(f"{name}: already installed", flush=True)
            continue
        print(f"{name}: downloading https://huggingface.co/{page} (4.2 GB)", flush=True)
        snapshot_download(page, revision=version, local_dir=folder)
        for file, expected in ((folder / "model.safetensors", model), (folder / "speech_tokenizer" / "model.safetensors", VOICE_CODEC)):
            if not is_right(file, expected):
                file.unlink(missing_ok=True)
                print(f"PROBLEM: {file.name} of {name} is damaged. It was removed: run Install.bat again.")
                return 1
        done.write_text(version)
        print(f"{name}: installed and checked", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
