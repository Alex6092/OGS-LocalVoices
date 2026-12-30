# OGS Local Voices

Free voices for your characters, made on your own computer: no subscription, no account, and your texts stay on your computer.

It installs [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS), a voice model by Qwen, and [faster-qwen3-tts](https://github.com/andimarafioti/faster-qwen3-tts), which makes it four to five times faster, in one folder, and connects it to [Dialogue & Quest Master](https://www.fab.com/listings/6598b2f6-b22c-4906-85bd-f8e6c9ad5b9c) for Unreal Engine. Any program that uses the OpenAI speech API can use it too.

- **Invent a voice**: describe it ("a warm, slightly hoarse voice of an old baker"), listen, and give it a name.
- **Copy a voice**: from 5 to 15 seconds of your own voice, or of a person who agreed to it.
- **Nine ready-made voices** that follow instructions such as "whispering, afraid".
- **Ten languages**: English, French, German, Spanish, Italian, Portuguese, Russian, Japanese, Korean and Chinese.

This is a free extra by Overwhelmed Guys Studio. It is not made nor supported by Qwen.

<img src="docs/page.png" width="600" alt="The page: describe a voice, listen to it, and keep it under a name. The voices already kept are listed below.">

## What you need

- Windows 10 or 11, 64 bits.
- An NVIDIA graphics card with 8 GB of memory, and a recent driver.
- 20 GB on your disk (26 GB free during the installation), and 16 GB to download. With the ready-made voices only: 12 GB (17 GB during the installation), and 8 GB to download.

## Install

1. Download this repository (**Code > Download ZIP**) and extract it to a short path, such as `C:\LocalVoices`.
2. Double-click **Install.bat**, and choose what to install. If the connection stops, run it again: it continues.
3. Double-click **Start.bat**. A page opens in your browser. Keep the black window open while you use the voices.

Windows may say that it protected your PC, because these files are not signed. They are short text files that you can read first: `Install.bat`, `Start.bat` and the `app` folder. Then click **More info > Run anyway**.

Nothing is kept outside of this folder. To uninstall, delete it. You can also move it.

**It does not change by itself**: the installer always takes the same versions of every program and model, and checks that the programs and the big model files are the right ones. Once installed, the voices do not need the Internet any more. Keep a copy of the folder if you want to be able to use them for years.

## Use the voices in Dialogue & Quest Master

This needs version 3.2 or later, which is not released yet. In **Project Settings > OGS - Dialogue Master - Dialogue Editor**:

| Setting | Value |
|---|---|
| Default Voice Provider | Speech Server |
| Speech Server Address | `http://127.0.0.1:8880` |
| Speech Server Extra Fields | `language` = `{language}` (only if your game is translated) |

Then choose a voice for each speaker. After you add a voice on the page, open the list of voices again in Unreal.

## Good to know

- **Speed**: one second of voice takes about 0.4 seconds with an RTX 4070 and a recent processor, and 0.8 seconds with an RTX 2060 SUPER and a processor of 2018. Lines are made one after the other.
- **Changing the kind of voice** loads another model, which takes a few seconds. A card with 8 GB keeps one model at a time.
- **Tone**: only the ready-made voices follow instructions. An invented or copied voice keeps the tone of its model: for a character who is often angry, make a second voice with an angry sample sentence.
- **Each version is different**. If a word is badly said, generate the line again. The same `seed` gives the same sound again.
- **Always listen** to the lines before you publish your game. In our tests, some words were badly pronounced, mostly when a ready-made voice speaks another language than its own. For these languages, prefer an invented voice.
- **Unreal and the voices share the graphics card**. If it is full, the voices become slow or stop with a message. Close the game preview, or the voices when you do not use them.

## Your voices

They are in the `voices` folder: a sound (`Old Baker.wav`), and its exact words (`Old Baker.txt`). You can add your own files there, copy them to another computer, or keep them with your project. A deleted voice goes to `voices/deleted`.

Only copy the voice of a person who agreed to it, and tell your players that the voices are generated if the store where you sell your game asks for it.

## Problems

| Message | What to do |
|---|---|
| No NVIDIA graphics card was found | Update the driver from the NVIDIA site, restart the computer, and run `Install.bat` again. |
| The graphics card does not have enough free memory | Close games, and other programs that use the graphics card. |
| Another program already uses the port 8880 | Open a Command Prompt in this folder and type `Start.bat 8881`. Use the same number in Unreal. |
| A download fails | Run `Install.bat` again. Some company networks and antivirus programs block huggingface.co or pypi.org. |

## Privacy

Only the installation uses the Internet. The server then works offline, answers only to the programs of your computer, and refuses the requests of web sites.

## For developers

- `POST /v1/audio/speech` with `input`, `voice`, `instructions`, `speed` (0.5 to 2), and in addition `language` and `seed`. The answer is a WAV file: 24 kHz, 16 bits, mono.
- `GET /v1/audio/voices` gives the names of the voices.
- `Install.bat -Models all -Yes` installs without asking anything.

## Licenses

The files of this repository are under the [MIT license](LICENSE). The programs and models that the installer downloads keep their own licenses: see [THIRD_PARTY.md](THIRD_PARTY.md). Qwen publishes Qwen3-TTS and its models under the Apache 2.0 license.
