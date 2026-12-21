# OxyAI Local Client

A private AI chat that runs **entirely on your own computer**. One Python file, a glass-style web interface, and no account or cloud needed. It downloads everything it needs on first start: the inference engine ([llama.cpp](https://github.com/ggml-org/llama.cpp)) and a model that fits your PC.

> Windows is the primary target. The app opens in an Edge/Chrome "app window" (or your default browser) and closes itself when you are done.

## Features

- **100% local** – your chats and images never leave your computer. The network is used only to download the engine and models.
- **First-run setup wizard** – detects your CPU, RAM, GPU and VRAM, then recommends the best model for your PC. One click: *Install & start*.
- **Model catalog + your own models** – pick from the built-in list, drop any `.gguf` file into the models folder, choose a file from your computer, or paste a Hugging Face link.
- **Vision support** – send images (paste with `Ctrl+V`, drag & drop, or attach) to models that understand them.
- **Streaming answers** with a Stop button, code blocks with *Copy* / *Save*, and chat history.
- **Reply language** – choose any of 40 languages for the AI's answers (or Auto).
- **Performance modes** – *Eco*, *Balanced*, *Max*. Lower process priority and fewer threads keep older PCs responsive. Optional *Reduce visual effects* for weak graphics.
- **Virtual memory (swap) switch** – one button in the settings asks Windows for permission and turns on automatic pagefile management.
- **30 themes** – dark and light palettes, each with its own colors and background animation.
- **Self-closing** – quits when you close the window or after a chosen idle time (5 min – 1 h, or never). It never quits while a download is running.
- **`oxyai://` launcher** – type `oxyai://` in the address bar of Edge/Chrome to start the app.
- **Robust by design** – the engine is restarted automatically if it crashes, downloads resume after interruptions, and errors are written to log files.

## Quick start

### Run from source

Requirements: **Python 3.8+** (`requests` is installed automatically on first run).

```bash
python chat.py
```

On first start the setup window opens:

1. Review the detected hardware and choose **CPU** or **GPU**.
2. Click **✨ Auto-select the best for my PC** (or pick a model yourself).
3. Press **Install & start**. The engine and model are downloaded, then you can chat.

### Build a single `OxyAI.exe`

1. Put `chat.py`, `icon.ico` and `zbuduj_exe.bat` in one folder.
2. Install **Python 3.12** (or any 3.10.1+; PyInstaller does not work with exactly 3.10.0).
3. Double-click `zbuduj_exe.bat`. The result is `dist\OxyAI.exe`.

### Build a Windows installer (optional)

1. Install [Inno Setup 6](https://jrsoftware.org/isdl.php).
2. Put `oxyai.iss` next to the files above and run `zbuduj_wszystko.bat`.
3. The installer is created at `output\Setup_OxyAI.exe`. It adds Start menu / desktop shortcuts and registers `oxyai://`.

## Models

The setup window recommends a model automatically:

- With a dedicated GPU, it picks the smartest model that **fully fits your VRAM** (with headroom for context).
- Without one, it picks the smartest model that runs well on the **CPU** and fits your RAM. With 4 or fewer CPU cores only small models are suggested.

| Model | Download* | RAM | Notes |
|---|---|---|---|
| SmolVLM 500M | ≈0.6 GB | 2 GB | Tiny vision model for very old PCs |
| Gemma 3 4B | ≈2.6 GB | 5 GB | Good first choice for older laptops |
| Gemma 4 E2B | ≈3.5 GB | 6 GB | Fast, images and audio |
| Gemma 4 E4B | ≈5.5 GB | 8 GB | Best balance for most laptops |
| Gemma 3 12B | ≈7.5 GB | 12 GB | Solid all-rounder (slow on CPU) |
| Gemma 4 26B-A4B | ≈18 GB | 24 GB | Mixture-of-experts, fast for its size |
| Gemma 4 31B | ≈19 GB | 32 GB | Smartest here, needs a strong GPU or lots of RAM |

\*Approximate sizes of Q4-quantized files; the exact size is shown in the progress bar. Model licenses are set by their authors – check them before redistributing.

### Adding your own model

Open **Models** in the sidebar, then use any of these:

- **Choose a file from my computer** – pick one or more `.gguf` files; they are copied into the models folder.
- **Paste a Hugging Face link** – a repo (`huggingface.co/owner/repo`) or a direct link to a `.gguf` file.
- **Drop files into the models folder** (the *Open models folder* button opens it). For image support also add the matching `mmproj` file (`MyModel.gguf` + `MyModel-mmproj.gguf`, or a single `mmproj*.gguf` for the whole folder).

## Performance tips

- **Eco** mode (default on weak PCs) uses half of the physical cores and a smaller context, so Windows stays smooth.
- Pick a smaller model first – speed depends mostly on model size.
- Turn on **Reduce visual effects** if the interface itself feels heavy.
- If free RAM is lower than the model size, enable **Virtual memory (swap)** in the sidebar. The model file is memory-mapped, so Windows can page parts of it to disk, but an SSD is strongly recommended.
- The engine starts with optimized flags (single slot, smaller batches, no warm-up); if the engine rejects a flag, the app automatically retries with simpler settings.

## How it works

```
 Browser window  ⇄  tiny local web server (Python, 127.0.0.1)  ⇄  llama-server (llama.cpp)
   chat UI            settings, downloads, history                 runs the model
```

- The server listens only on `127.0.0.1` (default port `47821`, any free port if busy). API calls need a random per-run token, so other websites cannot control it.
- Only one instance runs at a time; starting it again just re-opens the window.
- The page sends a heartbeat; when it stops (window closed, or idle for your chosen time) the app shuts down the engine and exits.

## Data and logs

Everything lives in `%LOCALAPPDATA%\OxyAI`:

| Path | Content |
|---|---|
| `models\` | Your models (with a `README.txt`), downloaded models in sub-folders |
| `engine\`, `engine_gpu\` | The downloaded llama.cpp engine (CPU build and GPU build) |
| `state.json` | Chat history and settings |
| `server.log` | Output of the AI engine |
| `crash.log`, `errors.log` | Application errors |

Uninstalling with the installer asks whether to delete this folder too.

## Troubleshooting

| Problem | What to do |
|---|---|
| Nothing opens | Check `crash.log` in the data folder. |
| *Setup failed* during download | Check your connection and start again – downloads resume. |
| The engine closes right after start | Open `server.log`. Usually not enough RAM: choose a smaller model or lower the performance mode. |
| `PyInstaller … IndexError: tuple index out of range` | You are using Python 3.10.0. Install 3.10.1+ (3.12 recommended). |
| `oxyai://` does nothing | Start the app once so it registers the address, then confirm the browser's "Open OxyAI?" prompt. |
| PC still lags | Use *Eco*, a smaller model, *Reduce visual effects*, and close heavy browser tabs. |

## Project files

| File | Purpose |
|---|---|
| `chat.py` | The entire application (server, UI, engine management) |
| `icon.ico` | Application icon |
| `zbuduj_exe.bat` | Builds `dist\OxyAI.exe` with PyInstaller |
| `zbuduj_wszystko.bat` | Builds the exe and the installer |
| `oxyai.iss` | Inno Setup installer script |

## Privacy

OxyAI has no telemetry and no accounts. Network requests go only to GitHub (engine download) and Hugging Face (model download), and only when you install or add something.

## Acknowledgements

- [llama.cpp](https://github.com/ggml-org/llama.cpp) – the inference engine
- [Hugging Face](https://huggingface.co) – model hosting; quantized files from `ggml-org` and `unsloth`
- Model authors (Google Gemma, SmolVLM and others)

## License

Add your license here (for example MIT) before publishing.
