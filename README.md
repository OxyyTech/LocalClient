# OxyAI Local Client

**Your own private AI chat that runs entirely on your PC.**
No account, no subscription, no cloud. Your conversations and images never leave your computer.

OxyAI sets everything up for you: it checks your hardware, recommends the best model for it, downloads it, and opens a beautiful glass-style chat window. When you close the window, it shuts itself down and leaves nothing running in the background.

## Download

Get the latest `Setup_OxyAI.exe` (installer) or `OxyAI.exe` (portable) from the **[Releases](../../releases)** page. Run it and follow the first-start wizard. That's all.

## Features

### Smart setup
- **Hardware detection** – reads your CPU, RAM, graphics card and VRAM.
- **"Best for my PC" recommendation** – one click selects the smartest model that fits your computer (on the GPU if you have a capable one, otherwise on the CPU).
- **Automatic downloads** – the AI engine and your chosen model are downloaded for you, with a progress bar. Interrupted downloads resume where they stopped.
- **CPU or GPU** – choose whether to use your graphics card; if it runs out of memory, OxyAI falls back to the CPU automatically.

### Models
- **Built-in catalog** from tiny models for very old laptops to large ones for powerful PCs, each with stars for intelligence, a speed rating and clear RAM requirements.
- **Bring your own** – add any `.gguf` model by picking a file from your computer, pasting a Hugging Face link, or simply dropping it into the models folder.
- **Vision** – attach images (`Ctrl+V`, drag & drop, or the 📎 button) and ask about them, with models that support it.

### Chat
- **Live streaming answers** with a **Stop** button.
- **Chat history** saved on your PC, with a list of past conversations.
- **Code blocks** with one-click **Copy** and **Save**.
- **Attach text/code files** and ask questions about them.
- **40 reply languages** – answers in the language you choose (or automatically in the one you write).
- **Adjustable creativity and length** – temperature slider and optional unlimited answer length.

### Made to be light
- **Performance modes**: *Eco* keeps older PCs smooth, *Balanced* is the default for modern PCs, *Max* squeezes out every bit of speed.
- **Low-priority engine** so the rest of Windows stays responsive while the AI thinks.
- **Reduce visual effects** option for weaker graphics cards.
- **Virtual memory switch** – turn on automatic Windows swap with one button (asks for permission) when RAM is tight.
- **Self-healing** – if the AI engine crashes, it is restarted automatically.

### Looks
- **Liquid-glass interface** with smooth animations.
- **30 themes** – dark and light palettes, each with its own colors and animated background style (drift, pulse, orbit, waves, aurora, sparkle, rain).

### Convenience
- **Closes itself** when you close the window, or after a chosen idle time (5 min – 1 hour, or never). It never closes in the middle of a download.
- **Start from your browser** – type `oxyai://` in the address bar of Edge or Chrome.
- **One instance** – starting it again just brings the window back.

## Getting started

1. Run `Setup_OxyAI.exe` (or `OxyAI.exe`).
2. In the setup window, check the detected hardware and press **✨ Auto-select the best for my PC**.
3. Press **Install & start** and wait for the download to finish.
4. Start chatting.

Later, open **Models** in the sidebar any time to switch models or add your own.

## Models

| Model | Download* | RAM | Good for |
|---|---|---|---|
| SmolVLM 500M | ≈0.6 GB | 2 GB | Very old or weak PCs |
| Gemma 3 4B | ≈2.6 GB | 5 GB | Older laptops |
| Gemma 4 E2B | ≈3.5 GB | 6 GB | Fast everyday use |
| Gemma 4 E4B | ≈5.5 GB | 8 GB | Best balance for most laptops |
| Gemma 3 12B | ≈7.5 GB | 12 GB | Quality on a PC with a GPU |
| Gemma 4 26B-A4B | ≈18 GB | 24 GB | Smart and fast for its size |
| Gemma 4 31B | ≈19 GB | 32 GB | Maximum intelligence |

\*Approximate. The exact size is shown while downloading. Models come from [Hugging Face](https://huggingface.co) and keep the licenses of their authors.

## Requirements

- Windows 10 or 11 (64-bit)
- 4 GB RAM minimum (8 GB or more recommended), a few GB of free disk space
- Microsoft Edge or Google Chrome (recommended; otherwise your default browser is used)
- Internet connection for the first-time download only; chatting works offline afterwards

## Privacy & safety

- **Runs locally.** The chat server listens only on your own computer (`127.0.0.1`) and is protected by a random per-session token.
- **No telemetry, no accounts, no ads.**
- **The only network traffic** is downloading the AI engine from GitHub ([llama.cpp](https://github.com/ggml-org/llama.cpp)) and models from Hugging Face – and only when you install or add something.
- Your data lives in `%LOCALAPPDATA%\OxyAI` and can be removed any time (the uninstaller offers to do it).

### Is it a virus?

No – and you don't have to take my word for it. This repository contains the complete source code of the program (`chat.py`), plus the files used to produce the executables, so you can read exactly what it does and build it yourself. Executables made with PyInstaller are sometimes flagged by antivirus programs as false positives, and Windows SmartScreen may show an "unknown publisher" notice for unsigned apps. If you prefer not to run the `.exe`, you can run `python chat.py` from the source instead.

## Repository contents

| File | Purpose |
|---|---|
| `chat.py` | The whole application – everything the program does is in this file |
| `zbuduj_exe.bat`, `zbuduj_wszystko.bat`, `oxyai.iss`, `icon.ico` | The exact build scripts and icon used to create the released executables |

## Data and logs

| Location (`%LOCALAPPDATA%\OxyAI`) | Content |
|---|---|
| `models\` | Your models and downloaded models (with a short README inside) |
| `engine\`, `engine_gpu\` | The downloaded AI engine |
| `state.json` | Chat history and settings |
| `crash.log`, `errors.log`, `server.log` | Logs for troubleshooting |

## Acknowledgements

- [llama.cpp](https://github.com/ggml-org/llama.cpp) – the inference engine that makes local AI possible
- [Hugging Face](https://huggingface.co) – model hosting
- The authors of the models: Google (Gemma), SmolVLM and others

## License

Released under the MIT License. See [LICENSE](LICENSE).
