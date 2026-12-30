"""Local voices for Dialogue & Quest Master, or for any program that uses the OpenAI speech API. Only this computer can reach it."""
import argparse
import ctypes
import io
import logging
import os
import socket
import sys
import threading
import time
import uuid
import warnings
import webbrowser
from collections import OrderedDict
from pathlib import Path
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parent
ROOT = APP.parent
# The models are already on the disk: nothing is downloaded nor sent while the server runs.
os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")

import uvicorn
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from pydantic import BaseModel

from engine import LANGUAGES, READY_VOICES, Engine, VoiceError, Voices, find_language

LOCAL_NAMES = ("127.0.0.1", "localhost")


def say(text):
    try:
        print(time.strftime("%H:%M:%S"), text, flush=True)
    except OSError:  # The window is gone: a voice must not fail for that.
        pass


def load_quietly():
    """Loads the components of Qwen. Their advice about optional tools (SoX, flash-attn) would only worry the user."""
    # The log stays open: some components keep it for their own messages.
    log, saved, streams = open(os.devnull, "w", encoding="utf-8", errors="ignore"), [os.dup(1), os.dup(2)], (sys.stdout, sys.stderr)
    sys.stdout.flush()
    sys.stderr.flush()
    try:
        # Python writes to a real window in another way than to a file: its own streams are replaced too, or the first message would fail.
        sys.stdout = sys.stderr = log
        os.dup2(log.fileno(), 1)
        os.dup2(log.fileno(), 2)
        warnings.filterwarnings("ignore")
        import faster_qwen3_tts
        import qwen_tts
        from transformers.utils import logging as transformers_logging
        transformers_logging.set_verbosity_error()
        transformers_logging.disable_progress_bar()
        logging.getLogger("faster_qwen3_tts").setLevel(logging.ERROR)
        log.flush()
    finally:
        sys.stdout, sys.stderr = streams
        for number, copy in enumerate(saved, 1):
            os.dup2(copy, number)
            os.close(copy)


def make_wav(sound, rate):
    import soundfile
    file = io.BytesIO()
    soundfile.write(file, sound, rate, format="WAV", subtype="PCM_16")
    return file.getvalue()


class Speech(BaseModel):
    """https://platform.openai.com/docs/api-reference/audio/createSpeech, with "language" and "seed" in addition."""
    input: str
    voice: str = ""
    model: str = ""
    instructions: str = ""
    response_format: str = "wav"
    speed: float = 1.0
    language: str = ""
    seed: int | None = None


class Invention(BaseModel):
    description: str
    text: str
    language: str = ""
    seed: int | None = None


class Keep(BaseModel):
    id: str
    name: str


def make_app(engine, port):
    app = FastAPI(title="OGS Local Voices", docs_url=None, redoc_url=None, openapi_url=None)
    voices, takes = engine.voices, OrderedDict()

    @app.middleware("http")
    async def only_this_computer(request: Request, call_next):
        # A web site open in the browser must not use this server.
        origin = request.headers.get("origin")
        if (urlsplit("//" + request.headers.get("host", "")).hostname not in LOCAL_NAMES
                or origin is not None and (urlsplit(origin).hostname not in LOCAL_NAMES or urlsplit(origin).port != port)):
            return fail("This server only answers to the programs of this computer.", 403)
        return await call_next(request)

    def fail(message, status):
        return JSONResponse({"error": {"message": message}}, status)

    @app.exception_handler(VoiceError)
    async def explained(_, error):
        say(f"Refused: {error}")
        return fail(str(error), error.status)

    @app.exception_handler(RequestValidationError)
    async def wrong_request(_, error):
        return fail("; ".join(f"{'.'.join(str(part) for part in item['loc'][1:])}: {item['msg']}" for item in error.errors()), 400)

    @app.exception_handler(Exception)
    async def unexpected(_, error):
        return fail(f"{type(error).__name__}: {error}", 500)

    # OpenAI speech API ----------------------------------------------------------------------------------------------
    @app.get("/v1/audio/voices")
    @app.get("/v1/voices")
    def list_voices():
        return {"voices": engine.get_voice_names()}

    @app.get("/v1/models")
    def list_models():
        return {"object": "list", "data": [{"id": "qwen3-tts", "object": "model", "owned_by": "local"}]}

    @app.post("/v1/audio/speech")
    def speak(request: Speech):
        if request.response_format not in ("wav", "pcm"):
            raise VoiceError("This server only makes WAV sounds: set response_format to wav.")
        sound, rate = engine.speak(request.input, request.voice, request.instructions, request.language, request.speed, request.seed)
        data = make_wav(sound, rate)
        return Response(data if request.response_format == "wav" else data[44:], media_type="audio/wav" if request.response_format == "wav" else "audio/pcm")

    # Page -----------------------------------------------------------------------------------------------------------
    @app.get("/")
    def page():
        return HTMLResponse((APP / "page.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})

    @app.get("/api/state")
    def state():
        return {"working": engine.working, "loaded": list(engine.loaded), "languages": list(LANGUAGES.values()),
                "installed": {kind: engine.is_installed(kind) for kind in ("ready", "saved", "invent")},
                "ready": [{"name": name, "language": language} for name, language in READY_VOICES.items()],
                "saved": [{key: voice[key] for key in ("name", "language", "description", "words")} for voice in voices.list()]}

    @app.post("/api/invent")
    def invent(request: Invention):
        sound, rate = engine.invent(request.description, request.text, request.language, request.seed)
        take = uuid.uuid4().hex
        takes[take] = (sound, rate, request.text, find_language(request.language), request.description.strip())
        while len(takes) > 30:
            takes.popitem(last=False)
        return Response(make_wav(sound, rate), media_type="audio/wav", headers={"X-Take": take})

    @app.post("/api/keep")
    def keep(request: Keep):
        if request.id not in takes:
            raise VoiceError("This voice is too old: create it again.", 404)
        return {"name": voices.save(request.name, *takes[request.id])}

    @app.post("/api/copy")
    def copy(name: str = Form(), words: str = Form(), language: str = Form(""), file: UploadFile = File()):
        import soundfile
        data = file.file.read(30 * 1024 * 1024 + 1)
        if len(data) > 30 * 1024 * 1024:
            raise VoiceError("This file is too big: 30 MB at most.")
        try:
            sound, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)
        except Exception:
            raise VoiceError("This sound could not be read: use a WAV, MP3, FLAC or OGG file.")
        seconds = len(sound) / rate
        if not 3 <= seconds <= 30:
            raise VoiceError(f"This sound lasts {seconds:.1f} s: use 3 to 30 seconds of a single voice, 5 to 15 is best.")
        return {"name": voices.save(name, sound.mean(axis=1), rate, words, find_language(language), "Copied voice")}

    @app.get("/api/voices/{name}/sound")
    def sound_of(name: str):
        voice = voices.find(name)
        if not voice:
            raise VoiceError(f"There is no voice named {name}.", 404)
        return Response(voice["file"].read_bytes(), media_type="audio/" + voice["file"].suffix[1:].lower().replace("mp3", "mpeg"))

    @app.delete("/api/voices/{name}")
    def delete(name: str):
        voices.delete(name)
        return {"deleted": name}

    return app


def prepare_windows():
    """Two habits of Windows that slow or stop a server."""
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetStdHandle.restype = ctypes.c_void_p
        kernel.GetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
        kernel.SetConsoleMode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        # A click in the window selects text, and pauses the program: this selection (QUICK_EDIT_MODE) is turned off.
        window, mode = kernel.GetStdHandle(ctypes.c_ulong(-10 & 0xFFFFFFFF)), ctypes.c_ulong()
        if kernel.GetConsoleMode(window, ctypes.byref(mode)):
            kernel.SetConsoleMode(window, mode.value & ~0x0040 | 0x0080)
    except (OSError, AttributeError):
        pass
    # Windows 11 may move a program without a visible window to the slow cores of the processor: the voices take twice as long.
    class State(ctypes.Structure):
        _fields_ = [("Version", ctypes.c_ulong), ("ControlMask", ctypes.c_ulong), ("StateMask", ctypes.c_ulong)]
    try:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessInformation.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong]
        state = State(1, 1, 0)  # EXECUTION_SPEED: controlled, and off.
        kernel.SetProcessInformation(kernel.GetCurrentProcess(), 4, ctypes.byref(state), ctypes.sizeof(state))
    except (OSError, AttributeError):
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", nargs="?", type=int, default=8880)
    parser.add_argument("--models", default=str(ROOT / "runtime" / "models"))
    parser.add_argument("--voices", default=str(ROOT / "voices"))
    parser.add_argument("--no-page", action="store_true", help="does not open the page in the browser")
    parser.add_argument("--check", action="store_true", help="says one sentence with each installed model, then stops")
    options = parser.parse_args()

    engine = Engine(options.models, Voices(options.voices), say)
    if not any(engine.is_installed(kind) for kind in ("ready", "saved", "invent")):
        print("No model is installed. Run Install.bat first.")
        return 1
    prepare_windows()
    load_quietly()
    if options.check:
        return check(engine)

    address = f"http://127.0.0.1:{options.port}"
    with socket.socket() as test:
        if test.connect_ex(("127.0.0.1", options.port)) == 0:
            print(f"Another program already uses the port {options.port}. If this server is already started, open {address}")
            print(f"Otherwise choose another port: Start.bat {options.port + 1}")
            return 1

    def welcome():
        while not server.started:
            time.sleep(0.1)
        print(f"\n  OGS Local Voices is ready: {address}\n\n  In Unreal: Project Settings > OGS - Dialogue Master - Dialogue Editor\n"
              f"    Default Voice Provider: Speech Server\n    Speech Server Address:  {address}\n\n  Close this window to stop the voices.\n", flush=True)
        if not options.no_page:
            webbrowser.open(address)
        engine.preload()

    server = uvicorn.Server(uvicorn.Config(make_app(engine, options.port), host="127.0.0.1", port=options.port, log_level="warning"))
    threading.Thread(target=welcome, daemon=True).start()
    server.run()
    return 0


def check(engine):
    import torch
    if not torch.cuda.is_available():
        print("PROBLEM: no NVIDIA graphics card was found. Update its driver, then run Install.bat again.")
        return 1
    print(f"Graphics card: {torch.cuda.get_device_name(0)}, {torch.cuda.mem_get_info()[1] / 1024 ** 3:.0f} GB")
    text = "Good morning, traveller. The bread is still warm, and the kettle is on."
    try:
        if engine.is_installed("ready"):
            engine.speak(text, "Ryan", language="English")
        if engine.is_installed("invent"):
            engine.invent("A warm, deep voice of an old man.", text, "English")
    except VoiceError as error:
        print(f"PROBLEM: {error}")
        return 1
    print("The voices work.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
