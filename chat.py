# -*- coding: utf-8 -*-
# OxyAI Local Client - Liquid Glass. Requires only: pip install requests
# Działa jako lokalny serwer + okno Edge/Chrome w trybie aplikacji (bez pywebview/pythonnet).
import threading, subprocess, json, os, sys, time, secrets, webbrowser, zipfile, shutil, re, importlib, importlib.util


def _pip(*pkgs):
    """Installs missing packages by itself, so the whole app is just this one file."""
    if getattr(sys, "frozen", False):        # in the built .exe all packages are already inside
        return
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
        exe = exe[:-5] + ".exe"
    try:
        subprocess.run([exe, "-m", "pip", "install", "--quiet", "--disable-pip-version-check", *pkgs], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300, creationflags=0x08000000 if os.name == "nt" else 0)
    except Exception:
        pass
    importlib.invalidate_caches()


try:
    import requests
except ImportError:
    _pip("requests")
    try:
        import requests
    except ImportError:
        if os.name == "nt":
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, "Could not install the 'requests' package automatically.\nOpen Command Prompt and run:  pip install requests", "OxyAI Local Client", 0x10)
        sys.exit(1)
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

BASE = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
# wszystkie dane programu (silnik, model, ustawienia, historia) w jednym miejscu
DATA = os.path.join(os.environ.get("LOCALAPPDATA", BASE), "OxyAI")
BIN, MODELS = os.path.join(DATA, "engine"), os.path.join(DATA, "models")
LOG, STATE = os.path.join(DATA, "server.log"), os.path.join(DATA, "state.json")
for _d in (DATA, BIN, MODELS):
    os.makedirs(_d, exist_ok=True)
if not os.path.exists(os.path.join(MODELS, "README.txt")):
    open(os.path.join(MODELS, "README.txt"), "w", encoding="utf-8").write("\n".join([
        "OXYAI LOCAL CLIENT - MODELS FOLDER", "===================================",
        "Put your own models in this folder and they will appear in the app.", "",
        "1. Copy a model file (*.gguf) here, e.g. Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        "2. Optional - for image understanding also copy the matching vision file",
        "   (its name contains 'mmproj', e.g. mmproj-Qwen2.5-VL-7B-F16.gguf).",
        "   If the folder has exactly one mmproj file, it is used for every model.",
        "   For a specific pair name them: MyModel.gguf + MyModel-mmproj.gguf",
        "3. In the app click 'Models', pick your file and press 'Use this model'.", "",
        "Models downloaded by the app are stored in sub-folders here.",
        "Delete a sub-folder to free disk space.",
        "Where to find models: https://huggingface.co (search for 'GGUF').",
        "Tip: Q4_K_M files are the best balance of quality and size.", ""]))
CFG = {"lang": "en"}
CHOICE, WAITING, CHOSEN = {"id": None}, threading.Event(), threading.Event()
# oficjalne wielomodalne modele ggml-org (lista z dokumentacji llama.cpp); rozmiary orientacyjne
CATALOG = [
    dict(id="smolvlm-500m", repo="ggml-org/SmolVLM-500M-Instruct-GGUF", name="SmolVLM 500M", gb=0.6, ram=2, speed=3, iq=1, cpu=True,
         en="Tiny vision model for very old or weak PCs (2-4 GB RAM). Simple answers, very fast.",
         pl="Maleńki model dla bardzo starych PC (2-4 GB RAM). Proste odpowiedzi, bardzo szybki."),
    dict(id="gemma3-4b", repo="ggml-org/gemma-3-4b-it-GGUF", name="Gemma 3 4B", gb=2.6, ram=5, speed=3, iq=2, cpu=True,
         en="Small but capable. Good first choice for older laptops (6-8 GB RAM). Understands images.",
         pl="Mały, ale zdolny. Dobry wybór na starsze laptopy (6-8 GB RAM). Rozumie obrazy."),
    dict(id="gemma4-e2b", repo="unsloth/gemma-4-E2B-it-GGUF", alt="ggml-org/gemma-4-E2B-it-GGUF", name="Gemma 4 E2B", gb=3.5, ram=6, speed=3, iq=2, cpu=True,
         en="Tiny and very fast. For weak PCs. Understands images and audio.",
         pl="Mały i bardzo szybki. Dla słabych PC. Rozumie obrazy i dźwięk."),
    dict(id="gemma4-e4b", repo="unsloth/gemma-4-E4B-it-GGUF", alt="ggml-org/gemma-4-E4B-it-GGUF", name="Gemma 4 E4B", gb=5.5, ram=8, speed=3, iq=3, cpu=True,
         en="Best balance of speed and quality for most laptops. Images and audio.",
         pl="Najlepszy kompromis szybkości i jakości dla większości laptopów. Obrazy i dźwięk."),
    dict(id="gemma3-12b", repo="ggml-org/gemma-3-12b-it-GGUF", name="Gemma 3 12B", gb=7.5, ram=12, speed=2, iq=3, cpu=False,
         en="Solid all-rounder, good with images and long answers.",
         pl="Solidny uniwersalny model, dobry w obrazach i długich odpowiedziach."),
    dict(id="gemma4-26b", repo="unsloth/gemma-4-26B-A4B-it-GGUF", alt="ggml-org/gemma-4-26B-A4B-it-GGUF", name="Gemma 4 26B-A4B", gb=18, ram=24, speed=2, iq=4, cpu=True,
         en="Mixture-of-experts: smart like a big model but only ~4B parameters work at a time, so it is fast on CPU.",
         pl="Mixture-of-experts: mądry jak duży model, ale pracuje tylko ~4B parametrów naraz, więc jest szybki na CPU."),
    dict(id="gemma4-31b", repo="unsloth/gemma-4-31B-it-GGUF", alt="ggml-org/gemma-4-31B-it-GGUF", name="Gemma 4 31B", gb=19, ram=32, speed=1, iq=5, cpu=False,
         en="The smartest option here. Slow on CPU, needs lots of RAM.",
         pl="Najmądrzejszy w tej liście. Wolny na CPU, potrzebuje dużo RAM."),
]
CAT = {m["id"]: m for m in CATALOG}
M = {
    "en": dict(start="Starting…", find_engine="Looking for the latest llama.cpp engine…", unpack="Unpacking the engine…",
               dl="Downloading: {label} · {done:.2f}{tot} GB", l_engine="llama.cpp engine", l_model="AI model",
               l_vision="vision module", choose="Choose a model to install", loading="Loading the model…", idle="Model unloaded to free memory – it reloads when you open OxyAI", working="Working…", copy="Copying {name} · {done:.2f}/{tot:.2f} GB",
               loading_s="Loading the model… {s}s", ready="Ready · {hw}", ready_noimg="Ready · {hw} · text-only mode",
               err_install="Setup failed: {e}. Restart the app (downloads resume).",
               err_port="Port {port} is busy (close the old llama-server.exe)",
               err_died="The server closed – see server.log in %LOCALAPPDATA%\\OxyAI"),
    "pl": dict(start="Start…", find_engine="Szukam najnowszego silnika llama.cpp…", unpack="Rozpakowuję silnik…",
               dl="Pobieranie: {label} · {done:.2f}{tot} GB", l_engine="silnik llama.cpp", l_model="model językowy",
               l_vision="moduł obrazów", choose="Wybierz model do instalacji", loading="Ładowanie modelu…",
               loading_s="Ładowanie modelu… {s}s", ready="Gotowy · {hw}", ready_noimg="Gotowy · {hw} · tryb bez obrazów",
               err_install="Instalacja nie powiodła się: {e}. Uruchom program ponownie (pobieranie zostanie wznowione).",
               err_port="Port {port} jest zajęty (zamknij stary llama-server.exe)",
               err_died="Serwer się zamknął – szczegóły w server.log (folder %LOCALAPPDATA%\\OxyAI)"),
}
OUT = os.path.expanduser("~/Downloads")
PORT, CTX = 8080, 8192
NOWIN = 0x08000000 if os.name == "nt" else 0
TOKEN = secrets.token_hex(16)          # chroni lokalne API przed obcymi stronami
STOP = threading.Event()
ST = {"state": "load", "key": "start", "kw": {}, "pct": None}
proc = None


def status(state, key, pct=None, **kw):
    ST.update(state=state, key=key, kw=kw, pct=pct)


def st_text():
    kw = dict(ST["kw"])
    if "label" in kw:
        kw["label"] = M["en"].get(kw["label"], kw["label"])
    return M["en"][ST["key"]].format(**kw)


def st_json():
    note, NOTE["t"] = NOTE["t"], None
    return json.dumps({"state": ST["state"], "text": st_text(), "pct": ST["pct"], "note": note})


def _mem():
    try:
        import ctypes

        class M(ctypes.Structure):
            _fields_ = [("l", ctypes.c_ulong), ("p", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("tp", "ap", "tv", "av", "tx", "ax", "ae")]
        m = M()
        m.l = ctypes.sizeof(M)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
        return m.tp / 2 ** 30, m.ap / 2 ** 30
    except Exception:
        return 16.0, 8.0


def ram_gb():
    return _mem()[0]


def ram_free_gb():
    return _mem()[1]


def cpu_info():
    """(nazwa, rdzenie fizyczne) - llama.cpp działa najlepiej na rdzeniach fizycznych, nie na wątkach HT."""
    if "cpu" not in _GPU:
        name, cores = "CPU", max(1, (os.cpu_count() or 2) // 2)
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command",
                                  "Get-CimInstance Win32_Processor | ForEach-Object { $_.Name + '|' + $_.NumberOfCores }"],
                                 capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL, creationflags=NOWIN).stdout.strip().splitlines()[0]
            n, c = out.rsplit("|", 1)
            name, cores = " ".join(n.split()), max(1, int(c))
        except Exception:
            pass
        _GPU["cpu"] = (name, cores)
    return _GPU["cpu"]


def _load_perf():
    try:
        v = open(os.path.join(DATA, "perf.txt"), encoding="utf-8").read().strip()
        if v in ("eco", "balanced", "max"):
            return v
    except Exception:
        pass
    return "eco" if (cpu_info()[1] <= 4 or ram_gb() <= 8) else "balanced"      # słabszy komputer: domyślnie tryb oszczędny


def threads_for(mode):
    cores = cpu_info()[1]
    return {"eco": max(1, cores // 2), "balanced": cores if cores <= 2 else cores - 1, "max": cores}[mode]


def ctx_for(mode):
    r = ram_gb()
    base = 2048 if r < 8 else 4096 if r < 16 else 8192
    return min(base, 4096) if mode == "eco" else base


def build_cmd(exe, model, mm, ngl, level):
    """level: opt (wszystkie optymalizacje) -> safe -> min. Gdy serwer nie zna jakiejś flagi, schodzimy poziom niżej."""
    t, c = str(threads_for(PERF["mode"])), str(ctx_for(PERF["mode"]))
    cmd = [exe, "-m", model, "-c", c, "--port", str(PORT)]
    if mm:
        cmd += ["--mmproj", mm]
    if ngl:
        cmd += ["-ngl", str(ngl)]
    if level == "opt":      # 1 slot, mniejsze porcje (mniej skoków pamięci), bez rozgrzewki (nie dociąga całego modelu do RAM naraz), bez wbudowanej strony
        cmd += ["-t", t, "-tb", t, "-np", "1", "-ub", "256", "--no-warmup", "--no-webui"]
    elif level == "safe":
        cmd += ["-t", t, "-np", "1"]
    return cmd


def bin_dir(mode):
    return BIN if mode == "cpu" else os.path.join(DATA, "engine_gpu")


def find_exe(mode="cpu"):
    for r, _, fs in os.walk(bin_dir(mode)):
        if "llama-server.exe" in fs:
            return os.path.join(r, "llama-server.exe")


_GPU = {}
WORKER = {"t": None}
def _load_idle():
    try:
        return int(open(os.path.join(DATA, "idle.txt"), encoding="utf-8").read().strip())
    except Exception:
        return 15


LAST, BYE, ACT, IDLE = {"t": 0.0}, {"t": 0.0}, {"t": time.time()}, {"min": _load_idle()}
PORTFILE, DL = os.path.join(DATA, "port.txt"), {"n": 0}
CANCEL, JOB, NOTE = threading.Event(), {"on": False}, {"t": None}      # tylko najnowszy wątek startowy ma prawo działać


def detect_gpus():
    if "v" not in _GPU:
        try:
            out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_VideoController | ForEach-Object Name"],
                                 capture_output=True, text=True, timeout=15, stdin=subprocess.DEVNULL, creationflags=NOWIN).stdout
            _GPU["v"] = [x.strip() for x in out.splitlines() if x.strip()]
        except Exception:
            _GPU["v"] = []
    return _GPU["v"]


def has_dgpu():       # karta dedykowana (zintegrowane Intel UHD / Radeon Graphics nie liczą się)
    return any(re.search(r"NVIDIA|GeForce|RTX|GTX|Radeon\s+(RX|Pro)|\bArc\b", n, re.I) for n in detect_gpus())


def saved_mode():
    try:
        v = open(os.path.join(DATA, "mode.txt"), encoding="utf-8").read().strip()
        return v if v in ("cpu", "gpu") else None
    except Exception:
        return None


HW = {"mode": saved_mode()}
PERF = {"mode": _load_perf()}


def hw_info():
    rec = recommend()[0]
    return {"mode": HW["mode"] or rec, "rec": rec, "gpus": detect_gpus()}


def vram_gb():
    """Największa pamięć karty (GB): nvidia-smi, a gdy go nie ma - rejestr Windows (AMD, Intel Arc)."""
    if "vram" in _GPU:
        return _GPU["vram"]
    best = 0.0
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"], capture_output=True,
                             text=True, timeout=8, stdin=subprocess.DEVNULL, creationflags=NOWIN).stdout
        best = max([float(x) / 1024 for x in out.split() if x.strip().isdigit()] or [0])
    except Exception:
        pass
    if not best:
        try:
            import winreg
            base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as k:
                for i in range(40):
                    try:
                        sub = winreg.EnumKey(k, i)
                    except OSError:
                        break
                    try:
                        with winreg.OpenKey(k, sub) as sk:
                            v = winreg.QueryValueEx(sk, "HardwareInformation.qwMemorySize")[0]
                            best = max(best, (int.from_bytes(v, "little") if isinstance(v, (bytes, bytearray)) else int(v)) / 2 ** 30)
                    except OSError:
                        pass
        except Exception:
            pass
    _GPU["vram"] = round(best, 1)
    return _GPU["vram"]


def recommend():
    """(tryb, id modelu, opis): najlepszy model, który w pełni mieści się w VRAM, a bez karty - najlepszy sensowny na CPU."""
    r, v, dg = ram_gb(), vram_gb(), has_dgpu()
    if dg and v >= 3:
        fit = [m for m in CATALOG if m["gb"] + 1.5 <= v]
        if fit:
            m = max(fit, key=lambda x: (x["iq"], x["gb"]))
            return "gpu", m["id"], f"{(detect_gpus() or ['Your GPU'])[0]} with {v:.0f} GB VRAM can run {m['name']} fully on the GPU (fast). RAM: {r:.0f} GB."
    cores = cpu_info()[1]
    lim = 1.0 if cores <= 2 else 4.0 if cores <= 4 else 99      # mało rdzeni = tylko małe modele
    fit = [m for m in CATALOG if m["cpu"] and m["ram"] <= r and m["gb"] <= lim] or [min(CATALOG, key=lambda x: x["gb"])]
    m = max(fit, key=lambda x: (x["iq"], x["gb"]))
    why = "No dedicated GPU with enough VRAM was detected" if not dg else f"Your GPU has only {v:.0f} GB VRAM, too little for the models here"
    return "cpu", m["id"], f"{why}. Best model for {r:.0f} GB RAM on the CPU: {m['name']}."


def fit_of(m):
    if has_dgpu() and vram_gb() >= m["gb"] + 1.5:
        return "gpu"
    return "cpu" if ram_gb() >= m["ram"] else "no"


def models_list():
    out, lp = [], os.path.join(BASE, "engine.gguf")
    if os.path.exists(lp):                    # model, który już leży obok programu
        gb = round(os.path.getsize(lp) / 2 ** 30, 1)
        out.append(dict(id="local", name="My model (engine.gguf)", gb=gb, ram=int(gb) + 3, speed=2, iq=3,
                        en="The model file already sitting next to the program. No download needed.",
                        pl="Plik modelu, który już leży obok programu. Bez pobierania."))
    for name, (m, _) in scan_models().items():
        gb = round(os.path.getsize(m) / 2 ** 30, 1)
        out.append(dict(id="file:" + name, name=name, gb=gb, ram=int(gb) + 3, speed=2, iq=3,
                        en="Your own model file from the models folder.", pl="Twój własny plik modelu z folderu models."))
    return out + [dict(m) for m in CATALOG]


def active_id():
    try:
        v = open(os.path.join(DATA, "active.txt"), encoding="utf-8").read().strip()
        return v if v in CAT or v == "local" or v.startswith("file:") else None
    except Exception:
        return None


def scan_models():
    """Każdy plik .gguf wrzucony do folderu models (poza plikami mmproj) jest osobnym modelem."""
    try:
        gg = [f for f in sorted(os.listdir(MODELS)) if f.lower().endswith(".gguf")]
    except OSError:
        return {}
    mms = [f for f in gg if "mmproj" in f.lower()]
    out = {}
    for f in gg:
        if "mmproj" in f.lower():
            continue
        mm = next((x for x in (f[:-5] + "-mmproj.gguf", "mmproj-" + f) if x in gg), None) or (mms[0] if len(mms) == 1 else None)
        out[f] = (os.path.join(MODELS, f), os.path.join(MODELS, mm) if mm else None)
    return out


def model_paths(mid):
    if mid.startswith("file:"):
        return scan_models().get(mid[5:], (None, None))
    d = BASE if mid == "local" else os.path.join(MODELS, mid)
    m, mm = (os.path.join(d, "engine.gguf") if mid == "local" else os.path.join(d, "model.gguf")), os.path.join(d, "mmproj.gguf")
    return (m, mm if os.path.exists(mm) else None) if os.path.exists(m) else (None, None)


def cancelled():
    th = threading.current_thread()
    return CANCEL.is_set() if getattr(th, "job", False) else WORKER["t"] is not th


def unique_path(folder, name):
    base, ext = os.path.splitext(os.path.basename(name))
    p, i = os.path.join(folder, base + ext), 1
    while os.path.exists(p):
        p, i = os.path.join(folder, f"{base}_{i}{ext}"), i + 1
    return p


def run_job(fn):
    """Runs fn in the background while the whole UI is locked; the previous status is restored afterwards."""
    if ST["state"] == "load" or JOB["on"]:
        return False
    prev = dict(ST)
    JOB["on"] = True
    CANCEL.clear()
    status("load", "working")

    def w():
        try:
            NOTE["t"] = fn() or "Done"
        except Exception as e:
            NOTE["t"] = "Cancelled" if str(e) == "cancelled" else f"Error: {e}"
        finally:
            JOB["on"] = False
            ST.update(prev)
    t = threading.Thread(target=w, daemon=True)
    t.job = True
    t.start()
    return True


def copy_with_progress(src, dst):
    tot, done, t = os.path.getsize(src), 0, 0
    tmp = dst + ".part"
    try:
        with open(src, "rb") as a, open(tmp, "wb") as b:
            while True:
                buf = a.read(8 << 20)
                if not buf:
                    break
                if cancelled():
                    raise RuntimeError("cancelled")
                b.write(buf)
                done += len(buf)
                if time.time() - t > .5:
                    t = time.time()
                    status("load", "copy", done * 100 // max(tot, 1), name=os.path.basename(src), done=done / 1e9, tot=tot / 1e9)
        os.replace(tmp, dst)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def add_file():
    import tkinter as tk
    from tkinter import filedialog
    r = tk.Tk()
    r.withdraw()
    r.attributes("-topmost", True)
    try:
        paths = filedialog.askopenfilenames(title="Choose model file(s) (.gguf)", filetypes=[("GGUF models", "*.gguf"), ("All files", "*.*")])
    finally:
        r.destroy()
    if not paths:
        raise RuntimeError("no file selected")
    n = 0
    for src in paths:
        if os.path.dirname(os.path.abspath(src)) != os.path.abspath(MODELS):
            copy_with_progress(src, unique_path(MODELS, src))
        n += 1
    return f"Added {n} file(s). Open Models to use them."


def add_url(u):
    m = re.match(r"https?://(?:www\.)?huggingface\.co/([^/\s]+/[^/?#\s]+)(?:/(?:blob|resolve)/([^/]+)/([^?#\s]+))?", u.strip())
    if not m:
        raise RuntimeError("paste a Hugging Face link (huggingface.co/owner/repo or a direct .gguf file link)")
    repo, rev, path = m.group(1), m.group(2) or "main", m.group(3)
    base = f"https://huggingface.co/{repo}/resolve/{rev}/"
    if path:
        if not path.lower().endswith(".gguf"):
            raise RuntimeError("the link must point to a .gguf file")
        download(base + path, unique_path(MODELS, path), os.path.basename(path))
        return "Downloaded. Open Models to use it."
    sib = requests.get(f"https://huggingface.co/api/models/{repo}?blobs=true", timeout=20).json().get("siblings")
    if not sib:
        raise RuntimeError("repository not found or private")
    gg = [x["rfilename"] for x in sib if x["rfilename"].lower().endswith(".gguf") and "/" not in x["rfilename"]]
    pick = lambda L, keys: next((f for k in keys for f in L if k in f.lower()), None)
    main = pick([f for f in gg if "mmproj" not in f.lower()], ["q4_k_m", "ud-q4_k_xl", "q4_k_s", "q4_0", "q5_k_m", "q8_0"])
    if not main:
        raise RuntimeError("no suitable quantized .gguf in that repo (paste a direct file link instead)")
    dest = unique_path(MODELS, main)
    download(base + main, dest, main)
    mm = pick([f for f in gg if "mmproj" in f.lower()], ["mmproj-f16", "f16", "q8_0", "mmproj"])
    if mm:
        download(base + mm, dest[:-5] + "-mmproj.gguf", mm)
    return "Downloaded. Open Models to use it."


def download(url, dest, label):
    DL["n"] += 1
    tmp = dest + ".part"                       # przerwane pobieranie jest wznawiane
    pos = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    with requests.get(url, stream=True, timeout=30, headers={"Range": f"bytes={pos}-"} if pos else {}) as r:
        if r.status_code == 416:
            return os.replace(tmp, dest)
        r.raise_for_status()
        if r.status_code != 206:
            pos = 0
        total, t = pos + int(r.headers.get("Content-Length", 0)), 0
        with open(tmp, "ab" if pos else "wb") as f:
            for chunk in r.iter_content(1 << 20):
                if cancelled():
                    raise RuntimeError("cancelled")
                f.write(chunk)
                pos += len(chunk)
                if time.time() - t > .5:
                    t = time.time()
                    status("load", "dl", pos * 100 // total if total else None, label=label, done=pos / 1e9,
                           tot=f"/{total / 1e9:.2f}" if total else "")
    os.replace(tmp, dest)


def find_asset(key, word):
    """Binarki llama.cpp mają tagi bNNNNN (a "latest" wskazuje na wydanie bez plików), więc szukamy na liście wydań."""
    hdr = {"User-Agent": "asystent"}
    page = requests.get("https://github.com/ggml-org/llama.cpp/releases", headers=hdr, timeout=25).text
    for tag in list(dict.fromkeys(re.findall(r"expanded_assets/(b\d+)", page)))[:8]:
        h = requests.get(f"https://github.com/ggml-org/llama.cpp/releases/expanded_assets/{tag}", headers=hdr, timeout=25).text
        hit = next((l for l in re.findall(r'href="([^"]+\.zip)"', h) if l.endswith(key)), None)
        if hit:
            return hit.rsplit("/", 1)[-1], ("https://github.com" + hit if hit.startswith("/") else hit)
    raise RuntimeError(f"no {key} package at github.com/ggml-org/llama.cpp/releases")


def setup_llama(mode):
    status("load", "find_engine")
    key, word = ("bin-win-vulkan-x64.zip", "vulkan") if mode == "gpu" else ("bin-win-cpu-x64.zip", "cpu")
    name, url = find_asset(key, word)
    z = os.path.join(DATA, name)
    download(url, z, "l_engine")
    status("load", "unpack")
    d = bin_dir(mode)
    shutil.rmtree(d, ignore_errors=True)
    with zipfile.ZipFile(z) as zf:
        zf.extractall(d)
    os.remove(z)


def setup_model(mid):
    if mid not in CAT:
        raise RuntimeError("model file not found in the models folder")
    m = CAT[mid]
    pick = lambda L, keys: next((f for k in keys for f, _ in L if k in f.lower()), None)
    for repo in [m["repo"], m.get("alt")]:
        if not repo:
            continue
        try:
            info = requests.get(f"https://huggingface.co/api/models/{repo}?blobs=true", timeout=20).json()
            gg = [(x["rfilename"], x.get("size") or 0) for x in info["siblings"]
                  if x["rfilename"].lower().endswith(".gguf") and "/" not in x["rfilename"]]
        except Exception:
            continue
        main = pick([x for x in gg if "mmproj" not in x[0].lower()], ["q4_k_m", "ud-q4_k_xl", "q4_k_s", "q4_0", "q5_k_m", "q8_0"])
        if not main:
            continue                           # repo ma tylko ogromne wersje BF16/F16 - szukamy dalej
        mm = pick([x for x in gg if "mmproj" in x[0].lower()], ["mmproj-f16", "f16", "q8_0", "mmproj"])
        d = os.path.join(MODELS, mid)
        os.makedirs(d, exist_ok=True)
        url = lambda f: f"https://huggingface.co/{repo}/resolve/main/{f}"
        download(url(main), os.path.join(d, "model.gguf"), "l_model")
        if mm:
            download(url(mm), os.path.join(d, "mmproj.gguf"), "l_vision")
        return
    raise RuntimeError("no suitable quantized model file found (check your internet connection)")


def choose(mid):
    if ST["state"] == "load" and not WAITING.is_set():
        return
    CHOICE["id"] = mid
    if WAITING.is_set():
        CHOSEN.set()
    else:
        threading.Thread(target=switch, daemon=True).start()


def switch():
    status("load", "loading")
    if proc and proc.poll() is None:
        proc.kill()
    start_server()


def start_server():
    global proc
    cur = threading.current_thread()
    WORKER["t"] = cur
    try:
        mid = CHOICE["id"] or active_id()
        if not mid:                                      # pierwszy start: lista modeli
            WAITING.set()
            status("choose", "choose")
            CHOSEN.wait()
            WAITING.clear()
            mid = CHOICE["id"]
        mode = HW["mode"] or saved_mode() or ("gpu" if has_dgpu() else "cpu")
        HW["mode"] = mode
        exe = find_exe(mode)
        if not exe:
            setup_llama(mode)
            exe = find_exe(mode)
        open(os.path.join(DATA, "mode.txt"), "w", encoding="utf-8").write(mode)
        if mid:
            model, mm = model_paths(mid)
            if not model:
                setup_model(mid)
                model, mm = model_paths(mid)
            open(os.path.join(DATA, "active.txt"), "w", encoding="utf-8").write(mid)
        else:
            model, mm = os.path.join(BASE, "engine.gguf"), os.path.join(BASE, "mmproj.gguf")
            mm = mm if os.path.exists(mm) else None
    except Exception as e:
        return status("err", "err_install", e=e) if WORKER["t"] is cur else None
    try:
        requests.get(f"http://127.0.0.1:{PORT}/health", timeout=1)
        return status("err", "err_port", port=PORT)
    except requests.RequestException:
        pass
    # GPU: najpierw wszystkie warstwy na kartę, a gdy zabraknie VRAM - automatycznie CPU
    attempts = [(g, v, lv) for g in ([99, 0] if mode == "gpu" else [0]) for v in ([True, False] if mm else [False]) for lv in ("opt", "safe", "min")]
    for ngl, vision, level in attempts:
        cmd = build_cmd(exe, model, mm if vision else None, ngl, level)
        if WORKER["t"] is not cur:
            return
        with open(LOG, "w", encoding="utf-8") as log:
            proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, creationflags=NOWIN | (0 if PERF["mode"] == "max" else 0x4000), cwd=os.path.dirname(exe))
        me = proc
        status("load", "loading")
        for i in range(300):
            time.sleep(1)
            if WORKER["t"] is not cur:
                return
            if me.poll() is not None:
                break
            try:
                if requests.get(f"http://127.0.0.1:{PORT}/health", timeout=2).status_code == 200:
                    status("ok", "ready" if vision else "ready_noimg", hw="GPU" if ngl else "CPU")
                    need, free = os.path.getsize(model) / 2 ** 30, ram_free_gb()
                    if free < need:
                        NOTE["t"] = (f"Only {free:.1f} GB of RAM is free but the model is {need:.1f} GB. It still runs (Windows swaps parts to disk) "
                                     "but slowly. Close other programs, choose a smaller model, or turn on Virtual memory in the sidebar.")
                    return
            except requests.RequestException:
                pass
            if i % 5 == 0:
                status("load", "loading_s", s=i)
    if WORKER["t"] is cur:
        status("err", "err_died")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="application/json", code=200):
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def authed(self):
        return self.headers.get("X-T") == TOKEN

    def do_GET(self):
        if self.path.startswith("/api/swap"):
            return self.send(json.dumps(swap_status()))
        if self.path.startswith("/api/sys"):
            n, c = cpu_info()
            return self.send(json.dumps({"perf": PERF["mode"], "cpu": n, "cores": c, "ram": round(ram_gb()), "free": round(ram_free_gb(), 1),
                                         "threads": threads_for(PERF["mode"]), "ctx": ctx_for(PERF["mode"]), "idle": IDLE["min"]}))
        if self.path.startswith("/api/ping"):
            LAST["t"] = time.time()
            if "a=1" in self.path:                  # the page reports real user activity (clicks, typing, generating)
                ACT["t"] = LAST["t"]
            return self.send("{}")
        if self.path.startswith("/api/status"):
            return self.send(st_json())
        if self.path.startswith("/api/state"):
            if not self.authed():
                return self.send("{}", code=403)
            try:
                return self.send(open(STATE, encoding="utf-8").read())
            except Exception:
                return self.send("{}")
        if self.path.startswith("/api/models"):
            if not self.authed():
                return self.send("{}", code=403)
            r, (rm, rid, why) = ram_gb(), recommend()
            return self.send(json.dumps({"ram": round(r), "rec": rid, "rec_mode": rm, "why": why, "vram": vram_gb(), "active": active_id(), "hw": hw_info(),
                                         "pc": {"cpus": os.cpu_count(), "disk": shutil.disk_usage(DATA).free // 2 ** 30},
                                         "models": [dict(m, installed=model_paths(m["id"])[0] is not None, fit=fit_of(m)) for m in models_list()]}))
        self.send(HTML.replace("__TOKEN__", TOKEN), "text/html")

    def do_POST(self):
        if self.path.startswith("/api/bye"):         # sent by the page when its window/tab is closed (sendBeacon cannot set headers)
            if self.path.endswith("t=" + TOKEN):
                BYE["t"] = time.time()
            return self.send("{}")
        if not self.authed():
            return self.send("{}", code=403)
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
        d = json.loads(raw or b"{}")
        if self.path == "/api/state":
            open(STATE, "w", encoding="utf-8").write(json.dumps(d, ensure_ascii=False))
            return self.send("{}")
        if self.path == "/api/stop":
            STOP.set()
            return self.send("{}")
        if self.path == "/api/save_code":
            name = os.path.basename(d.get("name", "kod.txt")) or "kod.txt"
            base, ext = os.path.splitext(name)
            p, i = os.path.join(OUT, name), 1
            while os.path.exists(p):
                p, i = os.path.join(OUT, f"{base}_{i}{ext}"), i + 1
            open(p, "w", encoding="utf-8").write(d.get("code", ""))
            return self.send(json.dumps({"path": p}))
        if self.path == "/api/lang":
            CFG["lang"] = "pl" if d.get("lang") == "pl" else "en"
            return self.send("{}")
        if self.path == "/api/hw":
            HW["mode"] = "gpu" if d.get("mode") == "gpu" else "cpu"
            return self.send("{}")
        if self.path == "/api/swap_on":
            return self.send(json.dumps({"ok": run_job(enable_swap)}))
        if self.path == "/api/idle":
            if str(d.get("min")) in ("0", "5", "15", "30", "60"):
                IDLE["min"] = int(d["min"])
                open(os.path.join(DATA, "idle.txt"), "w", encoding="utf-8").write(str(IDLE["min"]))
            return self.send("{}")
        if self.path == "/api/perf":
            if d.get("mode") in ("eco", "balanced", "max") and not busy():
                PERF["mode"] = d["mode"]
                open(os.path.join(DATA, "perf.txt"), "w", encoding="utf-8").write(d["mode"])
                if ST["state"] == "ok":
                    threading.Thread(target=switch, daemon=True).start()      # restart the engine with the new settings
            return self.send("{}")
        if self.path == "/api/add_file":
            return self.send(json.dumps({"ok": run_job(add_file)}))
        if self.path == "/api/add_url":
            u = str(d.get("url", ""))
            return self.send(json.dumps({"ok": run_job(lambda: add_url(u))}))
        if self.path == "/api/cancel":
            if JOB["on"]:
                CANCEL.set()
            else:
                WORKER["t"] = None
                threading.Thread(target=lambda: (time.sleep(.6), status("choose", "choose")), daemon=True).start()
            return self.send("{}")
        if self.path == "/api/open_models":
            try:
                os.startfile(MODELS)
            except Exception:
                pass
            return self.send("{}")
        if self.path == "/api/choose":
            if d.get("id") in CAT or d.get("id") == "local" or str(d.get("id")).startswith("file:"):
                choose(d["id"])
            return self.send("{}")
        if self.path == "/api/chat":
            return self.chat(d)
        self.send("{}", code=404)

    def chat(self, d):
        ACT["t"] = time.time()
        STOP.clear()
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        def w(o):
            self.wfile.write((json.dumps(o) + "\n").encode("utf-8"))
            self.wfile.flush()

        buf, last = [], time.time()
        try:
            body = {"messages": d["messages"], "temperature": d.get("temperature", .2),
                    "max_tokens": d.get("max_tokens", 2048), "stream": True}
            with requests.post(f"http://127.0.0.1:{PORT}/v1/chat/completions", json=body, stream=True, timeout=(10, 1800)) as r:
                if r.status_code != 200:
                    raise RuntimeError(f"Server {r.status_code}: {r.text[:300]}")
                for line in r.iter_lines():
                    if STOP.is_set():
                        break
                    line = line.decode("utf-8", "replace")
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    try:
                        c = json.loads(line[5:])["choices"][0]["delta"].get("content")
                    except Exception:
                        continue
                    if c:
                        buf.append(c)
                        if time.time() - last > 0.03:
                            w({"c": "".join(buf)})
                            buf, last = [], time.time()
            if buf:
                w({"c": "".join(buf)})
            w({"done": 1})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as e:
            try:
                w({"err": str(e)})
            except Exception:
                pass


def find_browser():
    roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData")]
    for rel in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"):
        for r in roots:
            if r and os.path.exists(os.path.join(r, rel)):
                return os.path.join(r, rel)
    try:
        import winreg
        for exe in ("msedge.exe", "chrome.exe"):
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                try:
                    with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe) as k:
                        v = winreg.QueryValue(k, None)
                        if v and os.path.exists(v):
                            return v
                except OSError:
                    pass
    except ImportError:
        pass
    return shutil.which("msedge") or shutil.which("chrome")


class Srv(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):      # błędy trafiają do pliku (exe nie ma konsoli)
        import traceback
        with open(os.path.join(DATA, "errors.log"), "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")


IS_WIN = os.name == "nt"


def _ps(cmd, timeout=30):
    return subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True, text=True, timeout=timeout,
                          stdin=subprocess.DEVNULL, creationflags=NOWIN)


def swap_status():
    """State of Windows virtual memory (pagefile): automatic or not, size, usage."""
    if not IS_WIN:
        return {"supported": False}
    try:
        out = _ps("$c=Get-CimInstance Win32_ComputerSystem; $u=Get-CimInstance Win32_PageFileUsage | Select-Object -First 1; "
                  "($c.AutomaticManagedPagefile.ToString()+'|'+[int]$u.AllocatedBaseSize+'|'+[int]$u.CurrentUsage)").stdout.strip().splitlines()[-1]
        a, size, used = out.split("|")
        try:
            free = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\").free // 2 ** 30
        except Exception:
            free = 0
        return {"supported": True, "auto": a.strip().lower() == "true", "size_mb": int(size), "used_mb": int(used), "disk_free_gb": free}
    except Exception:
        return {"supported": True, "auto": None}


def enable_swap():
    """Asks Windows for administrator rights (UAC window) and switches the pagefile to automatic management."""
    inner = "Get-CimInstance Win32_ComputerSystem | Set-CimInstance -Property @{AutomaticManagedPagefile=$true}"
    _ps(f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile','-Command','{inner}'", timeout=180)
    if not swap_status().get("auto"):
        raise RuntimeError("administrator permission was not granted (or Windows refused the change)")
    return "Automatic virtual memory is ON. Restart Windows once to apply it."


def watchdog():
    """If the engine dies while the app is 'ready' (out of memory, killed...), restart it - up to 3 times in a row."""
    fails, ok_since = 0, time.time()
    while True:
        time.sleep(5)
        try:
            if ST["state"] == "ok" and proc is not None and proc.poll() is not None:
                if fails >= 3:
                    status("err", "err_died")
                    continue
                fails += 1
                status("load", "loading")
                NOTE["t"] = "The AI engine stopped unexpectedly - restarting it..."
                threading.Thread(target=start_server, daemon=True).start()
            elif ST["state"] != "ok":
                ok_since = time.time()
            elif time.time() - ok_since > 300:
                fails = 0
        except Exception:
            pass


def busy():
    return ST["state"] == "load" or JOB["on"]


def auto_exit_loop(t0):
    """Returns (= the program quits and stops the AI engine) when the window was closed, the page stopped responding
    or nobody used the app for the chosen time. It never quits while a download / copy / model load is running."""
    while True:
        time.sleep(2)
        if busy():
            continue
        now = time.time()
        closed = BYE["t"] > LAST["t"] and now - BYE["t"] > 8            # window closed and nothing reopened within 8 s
        lost = now - (LAST["t"] or t0 + 90) > 150                       # no sign of life at all (frozen tab, crash)
        idle = IDLE["min"] > 0 and now - ACT["t"] > IDLE["min"] * 60    # not used for N minutes
        if closed or lost or idle:
            return


def register_protocol():
    """Typing oxyai:// in the address bar of Edge/Chrome starts the app (per-user registry entry, no admin rights needed)."""
    if not IS_WIN:
        return
    try:
        import winreg
        if getattr(sys, "frozen", False):
            cmd = f'"{sys.executable}" "%1"'
        else:
            pw = sys.executable[:-10] + "pythonw.exe" if sys.executable.lower().endswith("python.exe") else sys.executable
            cmd = f'"{pw}" "{os.path.abspath(__file__)}" "%1"'
        root = winreg.HKEY_CURRENT_USER
        with winreg.CreateKey(root, r"Software\Classes\oxyai") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:OxyAI Local Client")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(root, r"Software\Classes\oxyai\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, cmd)
    except Exception:
        pass


def make_server():
    for port in (47821, 0):                      # fixed port when free (stable bookmark), otherwise any free one
        try:
            return Srv(("127.0.0.1", port), H)
        except OSError:
            pass


def open_window(url):
    exe = find_browser()
    if exe:
        return subprocess.Popen([exe, f"--app={url}", "--window-size=1180,800", "--no-first-run",
                                 f"--user-data-dir={os.path.join(DATA, 'webdata')}"], stdin=subprocess.DEVNULL)
    webbrowser.open(url)


def other_instance():
    """URL of an already running OxyAI (so a second start just re-opens its window instead of starting a second server)."""
    try:
        port = int(open(PORTFILE, encoding="utf-8").read().strip())
        requests.get(f"http://127.0.0.1:{port}/api/ping", timeout=1).raise_for_status()
        return f"http://127.0.0.1:{port}/"
    except Exception:
        return None


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>OxyAI Local Client</title>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 64'%3E%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E%3Cstop offset='0' stop-color='%236f8dff'/%3E%3Cstop offset='1' stop-color='%23b052ff'/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect width='64' height='64' rx='16' fill='url(%23g)'/%3E%3Cpath d='M32 10l5 17 17 5-17 5-5 17-5-17-17-5 17-5z' fill='white'/%3E%3C/svg%3E"><style>
:root{--k:1;--c1:53,85,255;--c2:166,60,255;--c3:0,207,192;--acr:122,162,255;--ac2r:176,82,255;--st:255,255,255;--bg:#07080f;--t:#f2f4ff;--d:#aeb6da;--ba:.2;--gb:linear-gradient(rgba(6,8,20,.4),rgba(6,8,20,.4));--w:255,255,255;--g1:rgba(var(--w),.15);--g2:rgba(var(--w),.04);--b:rgba(var(--w),.2);--hl:rgba(var(--w),.38);--hv:rgba(var(--w),.18);--sh:rgba(0,0,0,.35);--ov:rgba(5,6,12,.6);--ac:rgb(var(--acr));--ac2:rgb(var(--ac2r));--sp:cubic-bezier(.34,1.56,.64,1)}
*{box-sizing:border-box;margin:0}
html,body{height:100%;overflow:hidden;background:var(--bg);color:var(--t);transition:background .6s;font:15px/1.55 "Segoe UI Variable","Segoe UI",system-ui,sans-serif}
.bg{position:fixed;inset:0;overflow:hidden}
.bl{position:absolute;border-radius:50%;will-change:transform,opacity}
.b1{width:60vmax;height:60vmax;background:radial-gradient(circle,rgba(var(--c1),.8),transparent 66%);left:-18%;top:-24%}
.b2{width:56vmax;height:56vmax;background:radial-gradient(circle,rgba(var(--c2),.75),transparent 66%);right:-16%;bottom:-26%}
.b3{width:44vmax;height:44vmax;background:radial-gradient(circle,rgba(var(--c3),.55),transparent 66%);left:32%;top:26%}
.stars{position:absolute;inset:0;display:none;background-image:radial-gradient(2px 2px at 12% 18%,rgba(var(--st),.95),transparent),radial-gradient(1.5px 1.5px at 28% 72%,rgba(var(--st),.8),transparent),radial-gradient(2px 2px at 44% 36%,rgba(var(--st),.9),transparent),radial-gradient(1.5px 1.5px at 63% 82%,rgba(var(--st),.8),transparent),radial-gradient(2px 2px at 78% 24%,rgba(var(--st),.95),transparent),radial-gradient(1.5px 1.5px at 90% 58%,rgba(var(--st),.8),transparent),radial-gradient(2px 2px at 8% 52%,rgba(var(--st),.85),transparent),radial-gradient(1.5px 1.5px at 55% 8%,rgba(var(--st),.9),transparent),radial-gradient(2px 2px at 35% 92%,rgba(var(--st),.8),transparent),radial-gradient(1.5px 1.5px at 85% 90%,rgba(var(--st),.85),transparent)}
body[data-anim=sparkle] .stars{display:block;animation:tw calc(4s*var(--k)) ease-in-out infinite alternate}
body[data-anim=drift] .b1,body[data-anim=sparkle] .b1{animation:f1 calc(24s*var(--k)) ease-in-out infinite alternate}
body[data-anim=drift] .b2,body[data-anim=sparkle] .b2{animation:f2 calc(28s*var(--k)) ease-in-out infinite alternate}
body[data-anim=drift] .b3,body[data-anim=sparkle] .b3{animation:f3 calc(32s*var(--k)) ease-in-out infinite alternate}
body[data-anim=pulse] .b1{animation:pu calc(9s*var(--k)) ease-in-out infinite}
body[data-anim=pulse] .b2{animation:pu calc(11s*var(--k)) ease-in-out infinite;animation-delay:calc(-4s*var(--k))}
body[data-anim=pulse] .b3{animation:pu calc(13s*var(--k)) ease-in-out infinite;animation-delay:calc(-8s*var(--k))}
body[data-anim=orbit] .b1{transform-origin:85% 85%;animation:ob calc(40s*var(--k)) linear infinite}
body[data-anim=orbit] .b2{transform-origin:15% 15%;animation:ob calc(52s*var(--k)) linear infinite reverse}
body[data-anim=orbit] .b3{transform-origin:50% 120%;animation:ob calc(64s*var(--k)) linear infinite}
body[data-anim=wave] .b1{animation:wv calc(18s*var(--k)) ease-in-out infinite}
body[data-anim=wave] .b2{animation:wv calc(23s*var(--k)) ease-in-out infinite reverse}
body[data-anim=wave] .b3{animation:wv calc(29s*var(--k)) ease-in-out infinite;animation-delay:calc(-9s*var(--k))}
body[data-anim=aurora] .b1{animation:au calc(14s*var(--k)) ease-in-out infinite}
body[data-anim=aurora] .b2{animation:au calc(18s*var(--k)) ease-in-out infinite;animation-delay:calc(-6s*var(--k))}
body[data-anim=aurora] .b3{animation:au calc(22s*var(--k)) ease-in-out infinite;animation-delay:calc(-11s*var(--k))}
body[data-anim=rain] .b1{animation:rn calc(9s*var(--k)) ease-in-out infinite alternate}
body[data-anim=rain] .b2{animation:rn calc(12s*var(--k)) ease-in-out infinite alternate;animation-delay:calc(-4s*var(--k))}
body[data-anim=rain] .b3{animation:rn calc(15s*var(--k)) ease-in-out infinite alternate;animation-delay:calc(-8s*var(--k))}
body.busy .bl,body.busy .stars{animation-play-state:paused}
@keyframes pu{0%,100%{transform:scale(.8);opacity:.6}50%{transform:scale(1.25);opacity:1}}
@keyframes ob{to{transform:rotate(360deg)}}
@keyframes wv{0%,100%{transform:translate(-12vw,0)}50%{transform:translate(12vw,-6vh)}}
@keyframes au{0%,100%{transform:translate(-8vw,4vh) skewX(-12deg) scale(1);opacity:.55}50%{transform:translate(10vw,-6vh) skewX(14deg) scale(1.2);opacity:1}}
@keyframes rn{from{transform:translateY(-28vh) scale(.7,1.3)}to{transform:translateY(28vh) scale(.7,1.3)}}
@keyframes tw{from{opacity:.25}to{opacity:1}}
@keyframes f1{to{transform:translate(32vw,26vh) scale(1.25)}}
@keyframes f2{to{transform:translate(-30vw,-24vh) scale(.85)}}
@keyframes f3{to{transform:translate(-18vw,22vh) scale(1.3)}}
.glass{position:relative;background:linear-gradient(135deg,var(--g1),var(--g2)),var(--gb);backdrop-filter:blur(18px) saturate(150%);-webkit-backdrop-filter:blur(18px) saturate(150%);border:1px solid var(--b);border-radius:24px;box-shadow:inset 0 1px 0 var(--hl),0 12px 40px var(--sh)}
.glass::after{content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;opacity:0;transition:opacity .35s;background:radial-gradient(280px circle at var(--mx,50%) var(--my,0),var(--hv),transparent 62%)}
.glass:hover::after{opacity:1}
#app{position:relative;display:grid;grid-template-columns:270px 1fr;gap:14px;height:100%;padding:14px}
#side{display:flex;flex-direction:column;padding:16px;gap:10px;min-height:0;transition:margin .5s var(--sp),opacity .4s}
h1{font-size:17px;font-weight:650;letter-spacing:.2px}
.st{display:flex;align-items:center;gap:8px;color:var(--d);font-size:12.5px}
.dot{width:9px;height:9px;border-radius:50%;background:#e5c07b;box-shadow:0 0 12px currentColor;color:#e5c07b;animation:pl 1.6s ease-in-out infinite}
.dot.ok{background:#52e08a;color:#52e08a;animation:none}.dot.err{background:#ff5f6d;color:#ff5f6d;animation:none}
@keyframes pl{50%{transform:scale(1.5);opacity:.5}}
.pb{height:5px;border-radius:5px;background:rgba(var(--w),.12);overflow:hidden;display:none}.pb.on{display:block}
.pb i{display:block;height:100%;width:0;background:linear-gradient(90deg,rgb(var(--acr)),rgb(var(--ac2r)));transition:width .5s}
.set{overflow-y:auto;max-height:52vh}
.set select{width:100%;margin-top:6px;background:rgba(var(--w),.1);color:var(--t);border:1px solid var(--b);border-radius:10px;padding:7px;font:inherit}.set option{background:var(--bg);color:var(--t)}
.two{display:flex;gap:8px}.two .btn{flex:1;padding:9px 6px}
.ov{position:fixed;inset:0;display:none;place-items:center;background:var(--ov);z-index:20}.ov.on{display:grid;animation:in .35s}
.mb{width:min(780px,92%);max-height:88vh;overflow:auto;padding:24px}.mb h2{font-size:22px}.mb h3{font-size:15px;margin:14px 0 4px}#hw{display:flex;gap:10px}#hw .mc{flex:1;margin:6px 0}#gpus{font-size:12px;color:var(--d)}.sub{color:var(--d);margin:4px 0 12px;font-size:13.5px}
.mc{display:grid;grid-template-columns:1fr auto;gap:3px 14px;padding:14px 16px;border-radius:18px;margin:10px 0;cursor:pointer;border:1px solid var(--b);background:rgba(var(--w),.07);transition:transform .35s var(--sp),background .25s}
.mc:hover{transform:translateY(-2px) scale(1.01);background:rgba(var(--w),.14)}.mc.rec{border-color:rgba(var(--acr),.85);box-shadow:0 0 0 1px rgba(var(--acr),.45)}.mc.no{opacity:.55}.mc.sel{background:rgba(var(--acr),.3);border-color:rgb(var(--acr))}#mgo:not(:disabled){background:linear-gradient(135deg,rgb(var(--acr)),rgb(var(--ac2r)));border:0;font-weight:600}#mgo:disabled{opacity:.4}
.mi{text-align:right;color:var(--ac);font-size:13px}.md{color:var(--d);font-size:13px}.mm{grid-column:1/-1;font-size:12.5px;color:var(--d)}
.tag{font-size:11px;padding:2px 8px;border-radius:999px;background:rgba(var(--acr),.28);margin-left:6px}
.btn{border:1px solid var(--b);background:rgba(var(--w),.09);color:var(--t);border-radius:14px;padding:9px 14px;font:inherit;cursor:pointer;transition:transform .35s var(--sp),background .25s}
.btn:hover{background:rgba(var(--w),.18);transform:translateY(-1px)}.btn:active{transform:scale(.94)}
#list{flex:1;overflow-y:auto;display:flex;flex-direction:column;gap:6px;min-height:0}
.ci{display:flex;justify-content:space-between;gap:6px;padding:9px 12px;border-radius:13px;cursor:pointer;color:var(--d);font-size:13.5px;transition:background .25s,transform .35s var(--sp);animation:in .5s var(--sp) backwards}
.ci span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ci:hover{background:rgba(var(--w),.1);transform:translateX(3px)}.ci.on{background:rgba(var(--acr),.22);color:var(--t)}
.ci i{font-style:normal;opacity:0}.ci:hover i{opacity:.7}
.set label{display:block;font-size:12px;color:var(--d);margin-top:8px}
.set input[type=range]{-webkit-appearance:none;appearance:none;display:block;width:100%;height:6px;border-radius:6px;margin:10px 0 4px;outline:0;cursor:pointer;background:linear-gradient(90deg,var(--ac) var(--p,50%),rgba(var(--w),.16) var(--p,50%))}
.set input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:18px;height:18px;border-radius:50%;background:linear-gradient(135deg,#fff,#c9d6ff);box-shadow:0 2px 10px rgba(0,0,0,.45),0 0 0 3px rgba(var(--acr),.35);transition:transform .3s var(--sp)}
.set input[type=range]::-webkit-slider-thumb:hover{transform:scale(1.25)}
.set input[type=range]:disabled{opacity:.35;cursor:default}
.set .ck{display:flex;align-items:center;gap:8px;cursor:pointer;color:var(--t)}.set .ck input{accent-color:var(--ac)}
#main{position:relative;display:flex;flex-direction:column;min-height:0;overflow:hidden}
#msgs{flex:1;overflow-y:auto;padding:26px 8% 170px}
#hero{position:absolute;inset:0;display:grid;place-content:center;text-align:center;pointer-events:none;transition:opacity .5s,transform .5s}
#hero h2{font-size:40px;font-weight:700;background:linear-gradient(120deg,var(--t),rgb(var(--acr)) 50%,rgb(var(--ac2r)));-webkit-background-clip:text;color:transparent;animation:fl 6s ease-in-out infinite}
#hero p{color:var(--d);margin-top:8px}.hid{opacity:0;transform:scale(.96)}
@keyframes fl{50%{transform:translateY(-8px)}}
@keyframes in{from{opacity:0;transform:translateY(16px) scale(.96);filter:blur(7px)}}
.m{max-width:86%;margin:0 0 16px;padding:12px 16px;border-radius:22px;animation:in .55s var(--sp) backwards;white-space:pre-wrap;word-wrap:break-word}
.m.u{margin-left:auto;background:linear-gradient(135deg,rgba(var(--acr),var(--ba)),rgba(var(--ac2r),calc(var(--ba)*.67))),var(--gb);border:1px solid rgba(var(--w),.28);border-bottom-right-radius:8px}
.m.a{border-bottom-left-radius:8px;background:rgba(var(--w),.09);border:1px solid rgba(var(--w),.16);box-shadow:inset 0 1px 0 rgba(var(--w),.25)}
.m img{max-width:220px;border-radius:12px;display:block;margin-top:8px}
.m code{background:rgba(var(--w),.14);padding:1px 6px;border-radius:6px;font:13px Consolas,monospace}
.code{margin:10px 0;border-radius:14px;background:#14172b;border:1px solid rgba(255,255,255,.14);overflow:hidden;white-space:normal}
.ch{display:flex;justify-content:space-between;padding:6px 12px;font-size:12px;color:var(--d);background:rgba(255,255,255,.07)}
.ch button{background:none;border:0;color:#9fb4ff;cursor:pointer;margin-left:10px;font:inherit}
.code pre{padding:12px 14px;overflow:auto;font:13px/1.5 Consolas,monospace;white-space:pre;max-height:420px}
.dots span{display:inline-block;width:8px;height:8px;margin:0 3px;border-radius:50%;background:var(--ac);animation:bn 1.1s ease-in-out infinite}
.dots span:nth-child(2){animation-delay:.15s}.dots span:nth-child(3){animation-delay:.3s}
@keyframes bn{0%,80%,100%{transform:scale(.5);opacity:.4}40%{transform:scale(1.2);opacity:1}}
#comp{position:absolute;left:50%;bottom:22px;transform:translateX(-50%);width:min(820px,90%);padding:10px 12px;border-radius:30px;transition:transform .5s var(--sp),box-shadow .4s}
#comp:focus-within{transform:translateX(-50%) translateY(-3px);box-shadow:inset 0 1px 0 rgba(var(--w),.4),0 0 0 1px rgba(var(--acr),.6),0 18px 60px rgba(90,120,255,.35)}
#chips{display:flex;flex-wrap:wrap;gap:6px;padding:0 6px}
.chip{display:flex;align-items:center;gap:6px;margin-bottom:8px;padding:4px 10px;border-radius:999px;background:rgba(var(--w),.12);font-size:12.5px;animation:in .4s var(--sp) backwards}
.chip img{width:22px;height:22px;object-fit:cover;border-radius:50%}.chip b{cursor:pointer;opacity:.7}
.row{display:flex;align-items:flex-end;gap:8px}
textarea{flex:1;resize:none;max-height:160px;background:none;border:0;outline:0;color:var(--t);font:inherit;padding:10px 8px}
.rb{width:42px;height:42px;border-radius:50%;padding:0;font-size:18px}
#send{background:linear-gradient(135deg,rgb(var(--acr)),rgb(var(--ac2r)));border:0;transition:transform .35s var(--sp),border-radius .4s var(--sp),box-shadow .3s;box-shadow:0 6px 22px rgba(120,100,255,.55)}
#send:hover{transform:scale(1.1) rotate(-6deg)}#send.stop{border-radius:14px;background:linear-gradient(135deg,#ff6f7f,#ff9a5f)}
#toast{position:fixed;left:50%;top:20px;transform:translate(-50%,-90px);padding:10px 18px;border-radius:999px;transition:transform .55s var(--sp);z-index:9;font-size:13px}
#toast.show{transform:translate(-50%,0)}
::-webkit-scrollbar{width:8px}::-webkit-scrollbar-thumb{background:rgba(var(--w),.18);border-radius:8px}
#send,#mgo:not(:disabled){color:#fff}.code pre{color:#e8ecff}.ch{color:#b9c2ee}h1 small{font-size:11px;font-weight:500;color:var(--d);letter-spacing:.4px}
body.lite .bl,body.lite .stars{animation:none!important}body.lite .glass{backdrop-filter:none!important;-webkit-backdrop-filter:none!important}body.lite .m,body.lite .ci,body.lite .chip,body.lite #hero h2{animation:none!important}
.recbox{margin:6px 0 8px;padding:12px 14px;border-radius:14px;background:rgba(var(--acr),.16);border:1px solid rgba(var(--acr),.45);font-size:13.5px}
.addm{display:flex;flex-direction:column;gap:8px;margin:6px 0}.urlrow{display:flex;gap:8px}.urlrow input{flex:1;min-width:0;background:rgba(var(--w),.1);border:1px solid var(--b);border-radius:12px;padding:9px 12px;color:var(--t);font:inherit;outline:0}
#tgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:12px 0}.tc{height:74px;border-radius:16px;cursor:pointer;display:flex;align-items:flex-end;padding:8px 10px;font-size:12.5px;font-weight:600;border:2px solid transparent;transition:transform .35s var(--sp)}
.tc:hover{transform:scale(1.05)}.tc.on{border-color:rgb(var(--acr));box-shadow:0 0 0 2px rgba(var(--acr),.35)}
#lock{z-index:40}.lk{text-align:center;width:min(460px,90%)}.spin{width:34px;height:34px;border-radius:50%;border:3px solid rgba(var(--w),.2);border-top-color:rgb(var(--acr));animation:sp 1s linear infinite;margin:0 auto 14px}@keyframes sp{to{transform:rotate(360deg)}}
#lock .pb{margin:14px 0}
@media(max-width:760px){#app{grid-template-columns:1fr}#side{display:none}}
@media(prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style></head><body data-anim="drift">
<div class="bg"><div class="bl b1"></div><div class="bl b2"></div><div class="bl b3"></div><div class="stars"></div></div>
<div id="app">
 <aside id="side" class="glass">
  <h1>✦ OxyAI <small>Local Client</small></h1>
  <div class="st"><div id="dot" class="dot"></div><span id="stx">Starting…</span></div>
  <div class="pb"><i id="pbi"></i></div>
  <button class="btn" id="new" data-i="new"></button>
  <div class="two"><button class="btn" id="mods" data-i="models"></button><button class="btn" id="themes" data-i="themes"></button></div>
  <div id="list"></div>
  <div class="set"><label><span data-i="temp"></span> <b id="tv"></b></label><input id="temp" type="range" min="0" max="1.5" step=".05">
  <label><span data-i="max"></span> <b id="mv"></b></label><input id="mt" type="range" min="128" max="8192" step="128"><label>Performance</label><select id="perf"><option value="eco">Eco – smooth PC, slower AI</option><option value="balanced">Balanced</option><option value="max">Max speed (PC may lag)</option></select>
  <div id="sysinfo" style="font-size:11.5px;color:var(--d);margin:4px 0 0"></div>
  <label>Auto-close when idle</label><select id="idle"><option value="5">After 5 minutes</option><option value="15">After 15 minutes</option><option value="30">After 30 minutes</option><option value="60">After 1 hour</option><option value="0">Never</option></select>
  <label class="ck"><input id="lite" type="checkbox"> Reduce visual effects</label>
  <label>Virtual memory (swap)</label><div id="swapinfo" style="font-size:11.5px;color:var(--d);margin:2px 0 6px"></div><button class="btn" id="swapbtn" style="width:100%;font-size:12.5px;padding:7px 8px" disabled>Checking…</button>
  <label><span data-i="rl"></span></label><select id="rl"></select>
  <label class="ck"><input id="inf" type="checkbox"> <span data-i="inf"></span></label></div>
 <div class="sub" style="font-size:11px;margin:0">Tip: type <b>oxyai://</b> in your browser's address bar to start OxyAI. It closes itself when you close the window.</div>
 </aside>
 <main id="main" class="glass">
  <div id="hero"><h2 data-i="h1"></h2><p data-i="h2"></p></div>
  <div id="msgs"></div>
  <div id="comp" class="glass"><div id="chips"></div>
   <div class="row"><button class="btn rb" id="att" title="">📎</button>
   <textarea id="in" rows="1" placeholder=""></textarea>
   <button class="btn rb" id="send" disabled>➤</button></div></div>
 </main></div>
<div id="mm" class="ov"><div class="glass mb"><h2 data-i="setup"></h2><div id="rec" class="recbox"></div><button class="btn" id="mrec" data-i="recbtn" style="width:100%"></button>
<h3 data-i="hwq"></h3><div id="hw"></div><div id="gpus"></div><h3 data-i="add"></h3><div class="addm"><button class="btn" id="madd" data-i="addfile"></button><div class="urlrow"><input id="murl" placeholder="" autocomplete="off" spellcheck="false"><button class="btn" id="mdl" data-i="dlb"></button></div></div>
<h3 data-i="pick"></h3><p class="sub" data-i="pickd"></p><div id="mcards"></div><button class="btn" id="mopen" data-i="open" style="margin-top:10px;width:100%"></button>
<div class="two" style="margin-top:12px"><button class="btn" id="mclose" data-i="close"></button><button class="btn" id="mgo" disabled></button></div></div></div>
<div id="tm" class="ov"><div class="glass mb"><h2>🎨 Themes</h2><p class="sub">30 themes · each has its own colors and background animation</p><div id="tgrid"></div><button class="btn" id="tclose" data-i="close" style="width:100%"></button></div></div>
<div id="lock" class="ov on" style="display:none"><div class="glass mb lk"><div class="spin"></div><h3 id="lkt">Working…</h3><p class="sub" id="lkn" style="display:none">You can close this window – the download keeps running in the background. Open OxyAI again to see the progress.</p><div class="pb on" id="lkb"><i id="lki"></i></div><button class="btn" id="lkc" data-i="cancel"></button></div></div>
<div id="toast" class="glass"></div><input id="file" type="file" multiple hidden>
<script>
const $=s=>document.querySelector(s),esc=s=>s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
const SYS='You are a helpful AI assistant: an expert programmer and image analyst. Reply in the language the user writes in. Always put code in ``` blocks with a language name.';
const EXT={python:'py',javascript:'js',js:'js',html:'html',css:'css',json:'json',bash:'sh',sh:'sh',cpp:'cpp',c:'c',java:'java',cs:'cs',ts:'ts',sql:'sql'};
const T={en:{new:'＋ New chat',models:'Models',temp:'Temperature:',max:'Max tokens:',inf:'∞ no limit',h1:'Hello 👋',h2:'Paste an image (Ctrl+V), drop a file, or just ask.',ph:'Type a message…  (Enter = send, Shift+Enter = new line)',att:'Attach',img:'Describe this image in detail.',files:'Analyze the attached files.',code:'code',copy:'Copy',save:'Save',bin:'Binary file – skipped',copied:'Copied',saved:'Saved: ',err:'Error – see the chat',setup:'Setup',hwq:'1. Do you have a dedicated graphics card?',hw_cpu:'No – use the CPU',hw_cpud:'Works on every PC. Slower and uses RAM.',hw_gpu:'Yes – use the GPU',hw_gpud:'NVIDIA, AMD or Intel Arc (via Vulkan). Much faster if the model fits in VRAM; falls back to CPU if not.',rec2:'Recommended',fgpu:'⚡ fits your GPU (fast)',fcpu:'runs on CPU',fslow:'runs on CPU (slow)',fno:'too big for this PC',recbtn:'✨ Auto-select the best for my PC',add:'Or add your own model',addfile:'📁 Choose a file from my computer…',dlb:'Download',urlph:'Paste a Hugging Face link (repo or .gguf file)',themes:'🎨 Themes',cancel:'Cancel',open:'📂 Open models folder (drop your own .gguf here)',rl:'AI reply language',use:'Use this model',started:'Starting… watch the status on the left',inst_btn:'Install & start',selm:'Select a model',nodl:'No download',pcl:'Your PC',thr:'threads',disk:'free disk',det:'Detected: ',pick:'2. Choose a model (click to install)',pickd:'Models are downloaded once from Hugging Face. Stars = intelligence, ⚡ = speed on CPU. You can also drop your own .gguf files into the models folder, then reopen this window.',close:'Close',rec:'Recommended for your PC',act:'Active',inst:'Installed',spd:'Speed',dl:'Download',low:'needs more RAM than detected'},
};
const t=k=>T.en[k]||k;
function applyLang(){document.querySelectorAll('[data-i]').forEach(e=>e.textContent=t(e.dataset.i));$('#in').placeholder=t('ph');$('#att').title=t('att');$('#murl').placeholder=t('urlph')}
const TH=[
['Midnight Glass','d','#07080f','#3555ff','#a63cff','#00cfc0','#9bb8ff','#c27aff','drift',1],
['Aurora','d','#040d12','#00b88a','#2b6bdc','#7b4ad8','#35e0b5','#6aa6ff','aurora',1],
['Sunset Blaze','d','#120707','#d9441f','#c91f66','#d98a12','#ff8a5c','#ff4f9a','pulse',1],
['Ocean Deep','d','#02101c','#0066d9','#009fd1','#0a3d91','#4db8ff','#3a7bff','wave',1],
['Neon Tokyo','d','#0a0614','#c800a0','#00a8c0','#6a00d6','#ff7aea','#29e6ff','sparkle',1],
['Emerald Forest','d','#04110a','#00995a','#5fae2e','#0a6b4a','#3fe08f','#9be04a','drift',1.2],
['Royal Violet','d','#0b0618','#6a30e0','#a83ad6','#3a2cff','#a98bff','#d17bff','orbit',1],
['Crimson Night','d','#100508','#c00d32','#7a0f3c','#d94a4a','#ff5a78','#ff8a5a','pulse',1.2],
['Cyber Lime','d','#070b04','#6f9a00','#00a870','#1f8fb8','#c3ff3a','#3affb0','sparkle',.9],
['Cosmic','d','#05030f','#4b2cff','#c22d8c','#2096c4','#a89bff','#ff7ad0','orbit',1.3],
['Graphite','d','#0c0d10','#5c6370','#7a8292','#3a3f4a','#9aa5ba','#c6cddc','drift',1.4],
['Lava','d','#0e0503','#d93200','#d98200','#a30f00','#ff7a2e','#ffc02e','wave',.8],
['Arctic Night','d','#040c14','#3aa0cc','#3a6fd9','#7ab8d6','#8fdcff','#7aa6ff','aurora',1.3],
['Mocha','d','#0f0a07','#a86f3e','#8a5a3c','#b98c5c','#d9a066','#f0c890','drift',1.5],
['Rose Gold Dark','d','#100709','#d96e90','#b9806c','#a03a68','#ff9fbe','#f0b8a0','pulse',1],
['Matrix','d','#020a03','#00c433','#007a0e','#00b872','#2bff6a','#00d98a','rain',.7],
['Deep Space','d','#02040d','#1a3cff','#6a00ff','#0087d6','#8aa2ff','#b08aff','sparkle',1.4],
['Toxic','d','#0a0d03','#7ea600','#b8a000','#00a844','#d2ff3a','#ffe93a','wave',1],
['Ink & Gold','d','#0a0a0a','#b8952a','#8a6d1f','#c4a94a','#e6c25a','#f7dc86','pulse',1.4],
['Vaporwave','d','#12062a','#d9449f','#019fcb','#9a4fd6','#ff8ad8','#4fd6ff','orbit',.9],
['Daylight','l','#eef2ff','#7aa2ff','#c9a6ff','#8be9ff','#3b5bdb','#7b3fe4','drift',1],
['Cotton Candy','l','#fff0f7','#ff9ad5','#9ad1ff','#d0b3ff','#c42a82','#5a4ad6','pulse',1.1],
['Mint Fresh','l','#eefaf4','#7ae0b5','#9ad9ff','#c9f5a8','#0f7d54','#1a7fae','wave',1.2],
['Peach Cream','l','#fff4ec','#ffb38a','#ffd78a','#ff9ab0','#b8481f','#a8305a','drift',1.2],
['Lavender Mist','l','#f4efff','#b79bff','#ffb3e6','#9bc3ff','#5a31b8','#9a2f9a','aurora',1],
['Sky Blue','l','#eaf6ff','#6ac0ff','#9ae0ff','#b8c8ff','#0f66ad','#3049b8','wave',1.3],
['Lemon Zest','l','#fffbe6','#ffe14d','#b8f06a','#ffc2d6','#7a5c00','#3f7a0c','sparkle',1],
['Sand Dune','l','#f7f1e6','#e6c49a','#d7a97a','#f0dcb8','#7a4a1c','#9a5a1c','orbit',1.2],
['Sakura','l','#fff1f5','#ffb7d0','#ffd9e6','#e8b7ff','#b02a5e','#7a32b0','sparkle',1.1],
['Paper White','l','#f6f7fb','#c9d3ff','#dfe6f5','#e8d9ff','#3140b8','#5a32b8','aurora',1.4]];
const MODE={d:{t:'#f2f4ff',d:'#aeb6da',ba:'.2',gb:'linear-gradient(rgba(6,8,20,.4),rgba(6,8,20,.4))',w:'255,255,255',g1:'rgba(255,255,255,.15)',g2:'rgba(255,255,255,.04)',b:'rgba(255,255,255,.2)',hl:'rgba(255,255,255,.38)',hv:'rgba(255,255,255,.18)',sh:'rgba(0,0,0,.35)',ov:'rgba(5,6,12,.6)',cs:'dark'},
l:{t:'#161a33',d:'#4f5784',ba:'.42',gb:'linear-gradient(transparent,transparent)',w:'20,24,60',g1:'rgba(255,255,255,.72)',g2:'rgba(255,255,255,.4)',b:'rgba(255,255,255,.9)',hl:'rgba(255,255,255,.95)',hv:'rgba(255,255,255,.7)',sh:'rgba(40,50,110,.18)',ov:'rgba(235,238,255,.6)',cs:'light'}};
const rgb=h=>[1,3,5].map(i=>parseInt(h.slice(i,i+2),16)).join(',');
function setTheme(i){const th=TH[i]||TH[0],m=MODE[th[1]],r=document.documentElement.style,v={bg:th[2],c1:rgb(th[3]),c2:rgb(th[4]),c3:rgb(th[5]),acr:rgb(th[6]),ac2r:rgb(th[7]),k:th[9],st:th[1]=='d'?'255,255,255':rgb(th[6])};
 ['t','d','w','g1','g2','gb','ba','b','hl','hv','sh','ov'].forEach(k=>v[k]=m[k]);for(const k in v)r.setProperty('--'+k,v[k]);r.colorScheme=m.cs;document.body.dataset.anim=th[8];S.cfg.theme=TH[i]?i:0}
function showThemes(){const g=$('#tgrid');g.innerHTML='';TH.forEach((th,i)=>{const e=document.createElement('div');e.className='tc'+(i==(S.cfg.theme||0)?' on':'');
 e.style.background=`radial-gradient(circle at 20% 30%,${th[3]},transparent 60%),radial-gradient(circle at 80% 30%,${th[4]},transparent 60%),radial-gradient(circle at 50% 95%,${th[5]},transparent 60%),${th[2]}`;
 e.innerHTML=`<span style="color:${MODE[th[1]].t}">${th[0]}</span>`;e.onclick=()=>{setTheme(i);save();g.querySelectorAll('.tc').forEach(x=>x.classList.remove('on'));e.classList.add('on')};g.appendChild(e)});$('#tm').classList.add('on')}
function LOCK(s,t,p){const k=$('#lock');if(s=='load'){k.style.display='grid';$('#lkt').textContent=t;$('#lkb').style.display=p!=null?'':'none';$('#lkn').style.display=p!=null?'':'none';$('#lkc').style.display=p!=null?'':'none';$('#lki').style.width=(p||0)+'%'}else k.style.display='none'}
function refresh(){fetch('/api/status').then(r=>r.json()).then(s=>{onStatus(s.state,s.text,s.pct);if(s.note){toast(s.note);loadSwap()}})}
async function loadSwap(){try{const w=await(await fetch('/api/swap')).json(),b=$('#swapbtn'),i=$('#swapinfo');
 if(!w.supported){i.textContent='Available on Windows only.';b.textContent='Not available';b.disabled=true;return}
 if(w.auto==null){i.textContent='Could not read the Windows setting.';b.textContent='Enable automatic virtual memory';b.disabled=false;return}
 i.textContent=(w.auto?'Automatic':'Manual / off')+` · file ${w.size_mb} MB, in use ${w.used_mb} MB · ${w.disk_free_gb} GB free on the system drive`;
 b.textContent=w.auto?'✓ Automatic virtual memory is on':'Enable automatic virtual memory';b.disabled=!!w.auto}catch(e){}}
async function loadSys(){try{const y=await(await fetch('/api/sys')).json();$('#perf').value=y.perf;$('#idle').value=String(y.idle);$('#sysinfo').textContent=`${y.cpu} · ${y.cores} cores · RAM ${y.ram} GB (${y.free} free) · using ${y.threads} threads`;if(S.cfg.lite===undefined){S.cfg.lite=y.perf=='eco';save();cfg()}}catch(e){}}
let sel=null;
async function showModels(){const d=await(await fetch('/api/models',{headers:{'X-T':TOKEN}})).json(),L='en',box=$('#mcards'),hw=$('#hw');box.innerHTML='';hw.innerHTML='';
 [['cpu','hw_cpu','hw_cpud'],['gpu','hw_gpu','hw_gpud']].forEach(([k,a,b])=>{const e=document.createElement('div');e.className='mc'+(d.hw.mode==k?' rec':'');
  e.innerHTML=`<div><b>${t(a)}</b>${d.hw.rec==k?`<span class="tag">⭐ ${t('rec2')}</span>`:''}</div><div class="md" style="grid-column:1/-1">${t(b)}</div>`;
  e.onclick=async()=>{await post('/api/hw',{mode:k});hw.querySelectorAll('.mc').forEach(x=>x.classList.remove('rec'));e.classList.add('rec')};hw.appendChild(e)});
 $('#gpus').textContent=t('pcl')+`: RAM ${d.ram} GB · CPU ${d.pc.cpus} ${t('thr')} · ${t('disk')} ${d.pc.disk} GB`+(d.hw.gpus.length?` · GPU: ${d.hw.gpus.join(', ')}`:'');
 d.models.forEach(m=>{const e=document.createElement('div'),low=d.ram<m.ram;e.dataset.id=m.id;e.className='mc'+(m.id==d.rec?' rec':'')+(low?' no':'');
  e.innerHTML=`<div><b>${esc(m.name)}</b>${m.id==d.rec?`<span class="tag">⭐ ${t('rec')}</span>`:''}${m.id==d.active?`<span class="tag">✔ ${t('act')}</span>`:m.installed?`<span class="tag">${t('inst')}</span>`:''}</div><div class="mi">${'★'.repeat(m.iq)}${'☆'.repeat(5-m.iq)}</div><div class="md">${esc(m[L])}</div><div class="mi">${t('spd')}: ${'⚡'.repeat(m.speed)}</div><div class="mm">${!m.repo?t('nodl'):t('dl')+' ≈ '+m.gb+' GB'} · RAM ≥ ${m.ram} GB · <b>${m.fit=='gpu'?t('fgpu'):m.fit=='cpu'?(m.cpu===false?t('fslow'):t('fcpu')):t('fno')}</b>${low?` · <span style="color:#e5484d">${t('low')} (${d.ram} GB)</span>`:''}</div>`;
  e.onclick=()=>{sel=m.id;box.querySelectorAll('.mc').forEach(x=>x.classList.remove('sel'));e.classList.add('sel');$('#mgo').disabled=false;$('#mgo').textContent=t(m.installed?'use':'inst_btn')};box.appendChild(e)});sel=null;$('#mgo').disabled=true;$('#mgo').textContent=t('selm');$('#mm').classList.add('on');
 $('#rec').textContent=d.why;$('#mrec').onclick=async()=>{await post('/api/hw',{mode:d.rec_mode});[...hw.children].forEach((x,i)=>x.classList.toggle('rec',(i==0)==(d.rec_mode=='cpu')));const c=box.querySelector('[data-id="'+d.rec+'"]');if(c){c.click();c.scrollIntoView({block:'center'})}};if(!d.active)$('#mrec').onclick()}
let S={chats:[],cfg:{temp:.2,max:2048,inf:true,lang:'en'}},cur=null,att=[],busy=false,ready=false,buf='',node=null,raf=0;
const TOKEN="__TOKEN__";let ctl=null;
const post=(p,b)=>fetch(p,{method:'POST',headers:{'X-T':TOKEN},body:JSON.stringify(b||{}),signal:p=='/api/chat'?ctl.signal:undefined}).then(r=>r.json());
function stop(){fetch('/api/stop',{method:'POST',headers:{'X-T':TOKEN}});ctl&&ctl.abort()}
async function run(messages,temperature,max_tokens){ctl=new AbortController();
 try{const r=await fetch('/api/chat',{method:'POST',headers:{'X-T':TOKEN},signal:ctl.signal,body:JSON.stringify({messages,temperature,max_tokens})});
  const rd=r.body.getReader(),dc=new TextDecoder();let q='';
  for(;;){const {value,done}=await rd.read();if(done)break;q+=dc.decode(value,{stream:true});let i;
   while((i=q.indexOf('\n'))>=0){const l=q.slice(0,i);q=q.slice(i+1);if(!l)continue;const o=JSON.parse(l);if(o.c)onChunk(o.c);if(o.err)return onError(o.err)}}
  onDone()}catch(e){e.name=='AbortError'?onDone():onError(e.message)}}
const save=()=>{fetch('/api/state',{method:'POST',headers:{'X-T':TOKEN},body:JSON.stringify(S)}).catch(()=>{})};
function toast(t){const e=$('#toast');e.textContent=t;e.classList.add('show');clearTimeout(toast.t);toast.t=setTimeout(()=>e.classList.remove('show'),2600)}
function md(src){return src.split(/(```[\s\S]*?```)/g).map(p=>{const m=p.match(/^```(\w*)[^\n]*\n([\s\S]*?)```$/);
 if(m)return`<div class="code"><div class="ch"><span>${m[1]||t('code')}</span><span><button data-a="copy">${t('copy')}</button><button data-a="save" data-l="${m[1].toLowerCase()}">${t('save')}</button></span></div><pre>${esc(m[2])}</pre></div>`;
 return esc(p).replace(/`([^`\n]+)`/g,'<code>$1</code>').replace(/\*\*([^*\n]+)\*\*/g,'<b>$1</b>')}).join('')}
function bubble(role,html){const d=document.createElement('div');d.className='m '+(role=='user'?'u':'a');d.innerHTML=html;$('#msgs').appendChild(d);$('#hero').classList.add('hid');scroll();return d}
const scroll=()=>{const m=$('#msgs');m.scrollTop=m.scrollHeight};
function renderList(){const l=$('#list');l.innerHTML='';S.chats.slice().reverse().forEach(c=>{const d=document.createElement('div');d.className='ci'+(c===cur?' on':'');d.innerHTML=`<span>${esc(c.title)}</span><i>✕</i>`;
 d.onclick=e=>{if(e.target.tagName=='I'){S.chats=S.chats.filter(x=>x!==c);if(cur===c)newChat();save();renderList();return}if(!busy)open(c)};l.appendChild(d)})}
function open(c){cur=c;$('#msgs').innerHTML='';$('#hero').classList.toggle('hid',c.msgs.length>0);c.msgs.forEach(m=>bubble(m.role,m.role=='user'?esc(m.content):md(m.content)));renderList()}
function newChat(){if(busy)return;cur=null;$('#msgs').innerHTML='';$('#hero').classList.remove('hid');att=[];chips();renderList()}
function chips(){const c=$('#chips');c.innerHTML='';att.forEach((a,i)=>{const e=document.createElement('div');e.className='chip';e.innerHTML=(a.img?`<img src="${a.img}">`:'📄')+`<span>${esc(a.name.slice(0,24))}</span><b>✕</b>`;e.querySelector('b').onclick=()=>{att.splice(i,1);chips()};c.appendChild(e)})}
async function addFile(f){if(f.type.startsWith('image/')){const bm=await createImageBitmap(f),k=Math.min(1,1024/Math.max(bm.width,bm.height)),cv=document.createElement('canvas');
 cv.width=bm.width*k;cv.height=bm.height*k;const x=cv.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,cv.width,cv.height);x.drawImage(bm,0,0,cv.width,cv.height);att.push({name:f.name||'obraz.png',img:cv.toDataURL('image/jpeg',.88)})}
 else{const t=await f.text();if(t.includes('\0'))return toast(t('bin'));att.push({name:f.name,txt:t.slice(0,20000)})}chips()}
async function send(){
 if(busy){stop();return}
 let q=$('#in').value.trim();if(!ready||(!q&&!att.length))return;
 const imgs=att.filter(a=>a.img),txts=att.filter(a=>a.txt);
 if(!q)q=imgs.length?t('img'):t('files');
 if(!cur){cur={title:q.slice(0,38),msgs:[]};S.chats.push(cur)}
 const prompt=txts.map(a=>`--- ${a.name} ---\n${a.txt}\n`).join('\n')+(txts.length?'\n':'')+'Zadanie: '+q;
 const content=imgs.length?[{type:'text',text:prompt},...imgs.map(a=>({type:'image_url',image_url:{url:a.img}}))]:prompt;
 const stored=q+(att.length?'\n📎 '+att.map(a=>a.name).join(', '):'');
 const hist=cur.msgs.slice(-12).map(m=>({role:m.role,content:m.content}));
 const u=bubble('user',esc(q)+imgs.map(a=>`<img src="${a.img}">`).join('')+(txts.length?'<br>📎 '+esc(txts.map(a=>a.name).join(', ')):''));
 cur.msgs.push({role:'user',content:stored});$('#in').value='';$('#in').style.height='auto';att=[];chips();renderList();
 node=bubble('assistant','<span class="dots"><span></span><span></span><span></span></span>');buf='';pend='';tn=null;
 busy=true;document.body.classList.add('busy');$('#send').classList.add('stop');$('#send').textContent='■';
 run([{role:'system',content:SYS+(S.cfg.rl?' Always reply in '+S.cfg.rl+'.':'')},...hist,{role:'user',content:content}],S.cfg.temp,S.cfg.inf?-1:S.cfg.max)}
let tn=null,pend='';
function paint(){raf=0;if(!tn){node.textContent='';tn=document.createTextNode('');node.appendChild(tn)}tn.appendData(pend);pend='';scroll()}
window.onChunk=t=>{buf+=t;pend+=t;if(!raf)raf=requestAnimationFrame(paint)};
function end(){busy=false;document.body.classList.remove('busy');$('#send').classList.remove('stop');$('#send').textContent='➤'}
window.onDone=()=>{cancelAnimationFrame(raf);raf=0;tn=null;pend='';node.innerHTML=md(buf);scroll();cur.msgs.push({role:'assistant',content:buf});end();save()};
window.onError=e=>{tn=null;pend='';node.innerHTML='<span style="color:#e5484d">⚠ '+esc(e)+'</span>';end();cur.msgs.pop();toast(t('err'))};
window.onStatus=(s,t,p)=>{if(s=='choose'){if(!window._ch){window._ch=1;showModels()}}else window._ch=0;LOCK(s,t,p);const pb=$('.pb');pb.classList.toggle('on',p!=null);if(p!=null)$('#pbi').style.width=p+'%';$('#dot').className='dot '+(s=='ok'?'ok':s=='err'?'err':'');$('#stx').textContent=t;ready=s=='ok';$('#send').disabled=!ready};
$('#send').onclick=send;$('#new').onclick=newChat;$('#att').onclick=()=>$('#file').click();
$('#file').onchange=async e=>{for(const f of e.target.files)await addFile(f);e.target.value=''};
$('#in').addEventListener('keydown',e=>{if(e.key=='Enter'&&!e.shiftKey){e.preventDefault();send()}});
$('#in').addEventListener('input',e=>{e.target.style.height='auto';e.target.style.height=Math.min(160,e.target.scrollHeight)+'px'});
document.addEventListener('paste',async e=>{for(const i of e.clipboardData.items)if(i.type.startsWith('image/')){e.preventDefault();await addFile(i.getAsFile())}});
addEventListener('dragover',e=>e.preventDefault());addEventListener('drop',async e=>{e.preventDefault();for(const f of e.dataTransfer.files)await addFile(f)});
$('#msgs').addEventListener('click',async e=>{const b=e.target.closest('button[data-a]');if(!b)return;const code=b.closest('.code').querySelector('pre').textContent;
 if(b.dataset.a=='copy'){await navigator.clipboard.writeText(code);toast(t('copied'))}
 else{const p=(await post('/api/save_code',{name:'kod_'+Date.now()+'.'+(EXT[b.dataset.l]||'txt'),code})).path;toast(t('saved')+p)}});
let pr=0;document.addEventListener('pointermove',e=>{if(pr)return;pr=requestAnimationFrame(()=>{pr=0;const g=e.target.closest&&e.target.closest('.glass');if(g){const r=g.getBoundingClientRect();g.style.setProperty('--mx',e.clientX-r.left+'px');g.style.setProperty('--my',e.clientY-r.top+'px')}})});
function cfg(){const t=$('#temp'),m=$('#mt');$('#tv').textContent=S.cfg.temp;$('#mv').textContent=S.cfg.inf?'∞':S.cfg.max;t.value=S.cfg.temp;m.value=S.cfg.max;$('#inf').checked=!!S.cfg.inf;$('#rl').value=S.cfg.rl||'';$('#lite').checked=!!S.cfg.lite;document.body.classList.toggle('lite',!!S.cfg.lite);m.disabled=!!S.cfg.inf;
 [t,m].forEach(e=>e.style.setProperty('--p',(e.value-e.min)/(e.max-e.min)*100+'%'))}
$('#temp').oninput=e=>{S.cfg.temp=+e.target.value;cfg();save()};$('#mt').oninput=e=>{S.cfg.max=+e.target.value;cfg();save()};
(async()=>{try{const s=await(await fetch('/api/state',{headers:{'X-T':TOKEN}})).json();S.chats=s.chats||[];S.cfg=Object.assign(S.cfg,s.cfg||{})}catch(e){}setTheme(S.cfg.theme||0);applyLang();cfg();renderList();loadSys();loadSwap()})();
(function poll(){fetch('/api/status').then(r=>r.json()).then(s=>{onStatus(s.state,s.text,s.pct);if(s.note){toast(s.note);loadSwap()}setTimeout(poll,s.state=='ok'?1500:s.state=='err'?3000:1000)}).catch(()=>setTimeout(poll,2000))})();
$('#inf').onchange=e=>{S.cfg.inf=e.target.checked;cfg();save()};
const LANGS=['Arabic','Bengali','Bulgarian','Chinese (Simplified)','Chinese (Traditional)','Croatian','Czech','Danish','Dutch','English','Estonian','Finnish','French','German','Greek','Hebrew','Hindi','Hungarian','Indonesian','Italian','Japanese','Korean','Latvian','Lithuanian','Norwegian','Persian','Polish','Portuguese','Romanian','Russian','Serbian','Slovak','Slovenian','Spanish','Swahili','Swedish','Thai','Turkish','Ukrainian','Vietnamese'];
$('#rl').innerHTML='<option value="">Auto</option>'+LANGS.map(l=>`<option>${l}</option>`).join('');$('#rl').onchange=e=>{S.cfg.rl=e.target.value;save()};
$('#mopen').onclick=()=>post('/api/open_models');let act=0;['pointerdown','keydown','wheel'].forEach(ev=>addEventListener(ev,()=>act=1,{passive:true}));
setInterval(()=>{fetch('/api/ping'+((act||busy)?'?a=1':'')).catch(()=>{});act=0},3000);
addEventListener('pagehide',()=>{try{navigator.sendBeacon('/api/bye?t='+TOKEN)}catch(e){}});
$('#mods').onclick=showModels;$('#mgo').onclick=async()=>{if(!sel)return;$('#mm').classList.remove('on');await post('/api/choose',{id:sel});toast(t('started'))};$('#mclose').onclick=()=>$('#mm').classList.remove('on');
$('#idle').onchange=e=>post('/api/idle',{min:+e.target.value});
$('#swapbtn').onclick=()=>{toast('Windows will ask for administrator permission…');post('/api/swap_on').then(refresh)};
$('#perf').onchange=e=>{post('/api/perf',{mode:e.target.value}).then(()=>{refresh();setTimeout(loadSys,600)})};$('#lite').onchange=e=>{S.cfg.lite=e.target.checked;cfg();save()};
$('#themes').onclick=showThemes;$('#tclose').onclick=()=>$('#tm').classList.remove('on');
$('#madd').onclick=()=>{$('#mm').classList.remove('on');post('/api/add_file').then(refresh)};
$('#mdl').onclick=()=>{const u=$('#murl').value.trim();if(!u)return toast(t('urlph'));$('#mm').classList.remove('on');$('#murl').value='';post('/api/add_url',{url:u}).then(refresh)};
$('#lkc').onclick=()=>post('/api/cancel').then(()=>setTimeout(refresh,800));
cfg();applyLang();
</script></body></html>"""

if __name__ == "__main__":
    srv = None
    try:
        register_protocol()
        old = other_instance()
        if old:                                   # already running: just show its window
            open_window(old)
            sys.exit(0)
        srv = make_server()
        url = f"http://127.0.0.1:{srv.server_address[1]}/"
        open(PORTFILE, "w", encoding="utf-8").write(str(srv.server_address[1]))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        threading.Thread(target=start_server, daemon=True).start()
        threading.Thread(target=watchdog, daemon=True).start()
        t0 = time.time()
        open_window(url)
        auto_exit_loop(t0)
        if DL["n"] and BYE["t"] > LAST["t"]:      # the window was closed during a download that has just finished
            try:
                import ctypes
                ctypes.windll.user32.MessageBoxW(0, "Downloads finished. Open OxyAI again to start chatting.", "OxyAI Local Client", 0x40)
            except Exception:
                pass
    except Exception:
        import traceback
        txt = traceback.format_exc()
        path = os.path.join(DATA, "crash.log")
        open(path, "w", encoding="utf-8").write(txt)
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"Crash log: {path}\n\n{txt[-700:]}", "OxyAI Local Client", 0x10)
        except Exception:
            pass
    finally:
        try:
            if proc and proc.poll() is None:
                proc.kill()
            if srv and open(PORTFILE, encoding="utf-8").read().strip() == str(srv.server_address[1]):
                os.remove(PORTFILE)
        except Exception:
            pass
