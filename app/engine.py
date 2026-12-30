"""The three Qwen3-TTS models and the voices of the user."""
import contextlib
import json
import re
import threading
import time
from pathlib import Path

import numpy as np

SOUND_FILES = (".wav", ".mp3", ".flac", ".ogg")
LANGUAGES = {"zh": "Chinese", "en": "English", "ja": "Japanese", "ko": "Korean", "de": "German",
             "fr": "French", "ru": "Russian", "pt": "Portuguese", "es": "Spanish", "it": "Italian"}
# Kind of voice -> folder of the model.
MODELS = {"ready": "CustomVoice", "saved": "Base", "invent": "VoiceDesign"}
# The nine voices of the CustomVoice model: name -> native language.
READY_VOICES = {"Ryan": "English", "Aiden": "English", "Vivian": "Chinese", "Serena": "Chinese", "Uncle_Fu": "Chinese",
                "Dylan": "Chinese", "Eric": "Chinese", "Ono_Anna": "Japanese", "Sohee": "Korean"}
# Sound steps (12.5 per second) that fit in the memory reserved for one line, with its text and its model voice.
MOST_STEPS = 2048
# A loaded model uses about 5 GB, and a little more while it speaks.
MEMORY_FOR_A_MODEL = 5.5 * 1024 ** 3
MEMORY_FOR_A_CLEARER_SOUND = 1.5 * 1024 ** 3


class VoiceError(Exception):
    """A problem that the user can understand and solve."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def find_language(text):
    """"French", "fr", "fr-FR" -> "French". None when it is unknown or automatic."""
    text = (text or "").strip()
    for code, name in LANGUAGES.items():
        if text.lower() == name.lower() or re.split(r"[-_]", text.lower())[0] == code:
            return name
    return None


def change_speed(sound, speed, rate):
    """Faster or slower without changing the pitch: overlapping pieces, each placed where it fits best (WSOLA)."""
    speed = min(max(float(speed), 0.5), 2.0)
    size, search = int(rate * 0.04), int(rate * 0.01)
    half = size // 2
    if abs(speed - 1.0) < 0.01 or len(sound) < size * 4:
        return sound
    window = np.hanning(size + 1)[:size].astype(np.float32)
    padded = np.concatenate([np.zeros(search, np.float32), sound.astype(np.float32), np.zeros(size + search * 2, np.float32)])
    count = int(len(sound) / speed / half)
    out, weight = np.zeros((count + 2) * half + size, np.float32), np.zeros((count + 2) * half + size, np.float32)
    natural = padded[search:search + size]
    for index in range(count + 1):
        start = search + int(index * half * speed)
        if start + size + search > len(padded):
            break
        area = padded[start - search:start + size + search]
        best = int(np.argmax(np.correlate(area, natural, "valid"))) if index else search
        position = start - search + best
        out[index * half:index * half + size] += padded[position:position + size] * window
        weight[index * half:index * half + size] += window
        following = position + half
        natural = padded[following:following + size]
        if len(natural) < size:
            break
    return (out / np.maximum(weight, 1e-3))[:int(len(sound) / speed)]


def load_fast_model(folder, dtype):
    """Same model and same calculations as the qwen-tts package, four to five times faster: the steps are recorded once on the card."""
    import torch
    from faster_qwen3_tts import FasterQwen3TTS, generate, predictor_graph, sampling
    from qwen_tts import Qwen3TTSTokenizer

    def in_32_bits(function):
        return lambda logits, *values, **options: function(logits.float(), *values, **options)

    # The original version draws each sound with 32-bit numbers, this one with the 16 bits of the model: do as the original.
    generate.sample_logits = predictor_graph.sample_logits = in_32_bits(sampling.sample_logits)
    generate.apply_repetition_penalty = in_32_bits(sampling.apply_repetition_penalty)
    model = FasterQwen3TTS.from_pretrained(str(folder), dtype=dtype, max_seq_len=MOST_STEPS)
    with contextlib.redirect_stdout(None):
        model.warmup()
    # The last step turns the choices of the model into sound. With 32-bit numbers, it is a little clearer, but needs more memory:
    # on a card that is almost full, it would slow everything down.
    if torch.cuda.mem_get_info()[0] > MEMORY_FOR_A_CLEARER_SOUND:
        decoder = Qwen3TTSTokenizer.from_pretrained(str(Path(folder) / "speech_tokenizer"), device_map="cuda:0", dtype=torch.float32)
        model.model.model.load_speech_tokenizer(decoder)
    return model


class Voices:
    """The voices of the user: one sound, its words in a text file with the same name, and an optional description."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def find(self, name):
        return next((voice for voice in self.list() if voice["name"].lower() == name.strip().lower()), None)

    def list(self):
        result = []
        for sound in sorted(self.folder.iterdir(), key=lambda path: path.name.lower()):
            if sound.suffix.lower() not in SOUND_FILES:
                continue
            words, details = sound.with_suffix(".txt"), {}
            try:
                details = json.loads(sound.with_suffix(".json").read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
            result.append({"name": sound.stem, "file": sound, "description": str(details.get("description", "")),
                           "language": find_language(str(details.get("language", ""))),
                           "words": words.read_text(encoding="utf-8-sig", errors="replace").strip() if words.is_file() else ""})
        return result

    def check_name(self, name):
        name = re.sub(r"\s+", " ", name or "").strip()
        if not name:
            raise VoiceError("Give a name to this voice.")
        if not re.fullmatch(r"[\w][\w '\-]{0,59}", name) or re.fullmatch(r"(?i)con|prn|aux|nul|com\d|lpt\d", name):
            raise VoiceError("Choose a name of 60 characters at most, with letters, numbers, spaces and hyphens.")
        if name.lower() in (voice.lower() for voice in READY_VOICES):
            raise VoiceError(f"{name} is one of the ready-made voices: choose another name.")
        if self.find(name):
            raise VoiceError(f"There is already a voice named {name}.", 409)
        return name

    def save(self, name, sound, rate, words, language, description):
        import soundfile
        name = self.check_name(name)
        if not (words or "").strip():
            raise VoiceError("Write the exact words said in the sound.")
        soundfile.write(self.folder / f"{name}.wav", sound, rate, subtype="PCM_16")
        (self.folder / f"{name}.txt").write_text(words.strip(), encoding="utf-8")
        (self.folder / f"{name}.json").write_text(json.dumps({"language": language or "", "description": description}, ensure_ascii=False, indent=1), encoding="utf-8")
        return name

    def delete(self, name):
        """Nothing is erased: the files go to the folder "deleted"."""
        voice = self.find(name)
        if not voice:
            raise VoiceError(f"There is no voice named {name}.", 404)
        bin_folder = self.folder / "deleted"
        bin_folder.mkdir(exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S-") + f"{time.time_ns() // 1000 % 1000000:06d}"
        for suffix in (voice["file"].suffix, ".txt", ".json"):
            file = voice["file"].with_suffix(suffix)
            if file.is_file():
                file.rename(bin_folder / f"{file.stem} {stamp}{suffix}")


class Engine:
    def __init__(self, models_folder, voices, say=print):
        self.models_folder, self.voices, self.say = Path(models_folder), voices, say
        self.loaded, self.used, self.prompts = {}, {}, {}
        self.lock = threading.Lock()
        self.working = ""

    def is_installed(self, kind):
        return (self.models_folder / MODELS[kind] / "model.safetensors").is_file()

    def get_voice_names(self):
        saved = [voice["name"] for voice in self.voices.list()] if self.is_installed("saved") else []
        return saved + (list(READY_VOICES) if self.is_installed("ready") else [])

    # Models ----------------------------------------------------------------------------------------------------------
    def _unload(self, kind):
        import gc
        import torch
        self.say(f"Unloading the {MODELS[kind]} model")
        del self.loaded[kind]
        if kind == "saved":
            self.prompts.clear()
        gc.collect()
        torch.cuda.empty_cache()

    def _load(self, kind):
        """The model for this kind of voice. The models used the longest ago leave the graphics card when it is full."""
        import torch
        self.used[kind] = time.time()
        if kind in self.loaded:
            return self.loaded[kind]
        if not self.is_installed(kind):
            raise VoiceError(f"The {MODELS[kind]} model is not installed. Run Install.bat again and choose it.", 409)
        if not torch.cuda.is_available():
            raise VoiceError("No NVIDIA graphics card was found. Update its driver, then restart.", 503)
        while self.loaded and torch.cuda.mem_get_info()[0] < MEMORY_FOR_A_MODEL:
            self._unload(min(self.loaded, key=lambda other: self.used.get(other, 0)))
        if torch.cuda.mem_get_info()[0] < MEMORY_FOR_A_MODEL:
            self.say("The graphics card is almost full: the voices may be very slow. Close a game or another program that uses it.")
        self.say(f"Loading the {MODELS[kind]} model...")
        start, previous = time.time(), self.working
        self.working = f"Loading the {MODELS[kind]} model"
        try:
            self.loaded[kind] = load_fast_model(self.models_folder / MODELS[kind], torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16)
        finally:
            self.working = previous
        self.say(f"{MODELS[kind]} is ready ({time.time() - start:.0f} s)")
        return self.loaded[kind]

    def _run(self, kind, what, text, action, seed=None):
        """Loads the model and makes one sound. Tries twice: the graphics card may be full, or the model may never end its sentence."""
        import torch
        # The model makes 12.5 pieces of sound per second. No line is said slower than 3 letters per second.
        most = int(min(MOST_STEPS - 600, 12.5 * (len(text) / 3 + 8)))
        with self.lock:
            self.working = what
            try:
                for attempt in range(2):
                    full, model = False, None
                    try:
                        model = self._load(kind)
                        if seed is not None:
                            torch.manual_seed((int(seed) + attempt) % 2 ** 63)
                        start = time.time()
                        sounds, rate = action(model, most)
                    except torch.cuda.OutOfMemoryError:
                        full = True
                    # Outside of the "except": the memory of the failed attempt is free here.
                    if full:
                        model = None
                        for other in list(self.loaded):
                            self._unload(other)
                        problem = VoiceError("The graphics card does not have enough free memory. Close the other programs that use it, such as a game or the Unreal Editor.", 503)
                    else:
                        sound = np.asarray(sounds[0], dtype=np.float32)
                        seconds = sound.size / rate
                        if seconds < 0.1 or seconds > most / 12.5 - 0.2:
                            problem = VoiceError("The model did not say this line correctly. Try again, or change the text.", 502)
                        else:
                            self.say(f"{what}: {seconds:.1f} s of voice in {time.time() - start:.1f} s")
                            return sound, rate
                    if not attempt:
                        self.say(f"{problem} Trying once more...")
                raise problem
            finally:
                self.working = ""

    def preload(self):
        """The first sentence does not wait for the model."""
        kind = "saved" if self.is_installed("saved") and self.voices.list() else "ready" if self.is_installed("ready") else "saved"
        try:
            with self.lock:
                self._load(kind)
        except Exception as error:  # Said again, with details, when a sentence is asked.
            self.say(f"Could not load the model now: {error}")

    # Voices ----------------------------------------------------------------------------------------------------------
    def speak(self, text, voice, instructions="", language=None, speed=1.0, seed=None):
        text = (text or "").strip()
        if not text:
            raise VoiceError("The text is empty.")
        if len(text) > 1000:
            raise VoiceError("The text is too long: 1000 characters at most for each line.")
        language = find_language(language)
        saved = self.voices.find(voice or "")
        ready = next((name for name in READY_VOICES if name.lower() == (voice or "").strip().lower()), None)
        if saved:
            def action(model, most):
                stamp = (saved["file"], saved["file"].stat().st_mtime, saved["words"])
                if self.prompts.get(saved["name"], (None,))[0] != stamp:
                    import soundfile
                    sound, rate = soundfile.read(saved["file"], dtype="float32", always_2d=True)
                    # Without its words, the copy is less precise.
                    prompt = model.model.create_voice_clone_prompt((sound.mean(axis=1), rate), saved["words"] or None, x_vector_only_mode=not saved["words"])
                    self.prompts[saved["name"]] = (stamp, prompt)
                return model.generate_voice_clone(text=text, language=language or saved["language"] or "Auto", voice_clone_prompt=self.prompts[saved["name"]][1], max_new_tokens=most)
            sound, rate = self._run("saved", saved["name"], text, action, seed)
        elif ready:
            sound, rate = self._run("ready", ready, text, lambda model, most: model.generate_custom_voice(
                text=text, speaker=ready.lower(), language=language or "Auto", instruct=(instructions or "").strip() or None, max_new_tokens=most), seed)
        else:
            raise VoiceError(f"There is no voice named '{voice}'. Voices: {', '.join(self.get_voice_names()) or 'none'}.", 404)
        return change_speed(sound, speed or 1.0, rate), rate

    def invent(self, description, text, language=None, seed=None):
        if not (description or "").strip():
            raise VoiceError("Describe the voice.")
        if not 20 <= len((text or "").strip()) <= 400:
            raise VoiceError("The sample sentence must have between 20 and 400 characters: this sound becomes the model of the voice.")
        text = text.strip()
        return self._run("invent", "New voice", text, lambda model, most: model.generate_voice_design(
            text=text, instruct=description.strip()[:1000], language=find_language(language) or "Auto", max_new_tokens=most), seed)
