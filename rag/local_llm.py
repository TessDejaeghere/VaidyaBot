"""Open-source taalmodel op deze computer (llama.cpp), als keuze naast OpenRouter. Werkt zonder internet.

Map local_llm/: ergens daarin llama-server.exe en één .gguf-bestand. Of local_llm/config.json met
{"server": "...", "model": "...", "name": "..."} als ze elders staan. Ontbreekt dit, dan biedt de app de keuze niet aan.
De server start pas bij de eerste vraag, luistert alleen op deze computer en stopt altijd mee met de app.
"""
import atexit
import ctypes
import json
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from .paths import USER_DATA

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / "local_llm"
LOG = USER_DATA / "local_llm.log"
CONTEXT = 8192
START_TIMEOUT = 300  # eerste keer enkele GB van schijf lezen

_lock = threading.Lock()  # één vraag tegelijk: twee tegelijk maakt een gewone laptop onbruikbaar traag
_proc: subprocess.Popen | None = None
_url = _key = ""
_job = None
_cancel = threading.Event()


class LocalModelError(RuntimeError):
    pass


def config() -> dict | None:
    """{"server", "model", "name"} of None als er geen lokaal model geïnstalleerd is."""
    f = DIR / "config.json"
    c = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    server = Path(c["server"]) if c.get("server") else next(iter(sorted(DIR.rglob("llama-server*"))), None)
    model = Path(c["model"]) if c.get("model") else next(iter(sorted(DIR.rglob("*.gguf"))), None)
    if not (server and model and server.is_file() and model.is_file()):
        return None
    return {"server": server, "model": model, "name": c.get("name") or re.sub(r"[-.](Q\d\w*|IQ\d\w*|F16|BF16)$", "", model.stem, flags=re.I)}


def available() -> bool:
    return config() is not None


def _tie_to_app(proc: subprocess.Popen) -> None:
    """Windows-job: ook als de app hard wordt afgesloten, blijft het model niet in het geheugen hangen."""
    global _job
    if sys.platform != "win32":
        return
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [("a", ctypes.c_int64), ("b", ctypes.c_int64), ("LimitFlags", w.DWORD), ("c", ctypes.c_size_t),
                    ("d", ctypes.c_size_t), ("e", w.DWORD), ("f", ctypes.c_size_t), ("g", w.DWORD), ("h", w.DWORD)]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("mem", ctypes.c_size_t * 4)]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    if _job is None:
        job, info = k.CreateJobObjectW(None, None), Extended()
        info.basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not job or not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
            return
        _job = job
    k.AssignProcessToJobObject(_job, int(proc._handle))


def stop() -> None:
    global _proc
    if _proc and _proc.poll() is None:
        _proc.terminate()
        try:
            _proc.wait(10)
        except subprocess.TimeoutExpired:
            _proc.kill()
    _proc = None


atexit.register(stop)


def cancel() -> None:
    """Stopknop: het lopende antwoord afbreken, zodat de volgende vraag niet hoeft te wachten."""
    _cancel.set()


def cancelled() -> bool:
    return _cancel.is_set()


def _start() -> None:
    global _proc, _url, _key
    if _proc and _proc.poll() is None:
        return
    c = config()
    if not c:
        raise LocalModelError("not installed")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    _url, _key = f"http://127.0.0.1:{port}", secrets.token_urlsafe(24)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("w", encoding="utf-8") as log:
        _proc = subprocess.Popen(
            [str(c["server"]), "-m", str(c["model"]), "--host", "127.0.0.1", "--port", str(port), "--api-key", _key,
             "-c", str(CONTEXT), "-np", "1"],
            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=c["server"].parent,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    _tie_to_app(_proc)
    t0 = time.time()
    while time.time() - t0 < START_TIMEOUT:
        if _proc.poll() is not None:
            raise LocalModelError(f"the model stopped while loading (see {LOG.name})")
        try:
            with urllib.request.urlopen(f"{_url}/health", timeout=5) as r:
                if r.status == 200:
                    return
        except OSError:  # nog aan het laden (503) of nog niet bereikbaar
            pass
        time.sleep(0.5)
    stop()
    raise LocalModelError("the model took too long to load")


def running() -> bool:
    return _proc is not None and _proc.poll() is None


def chat(messages: list[dict], max_tokens: int = 900, temperature: float = 0.0, on_token=None) -> str:
    """Antwoord als tekst; on_token krijgt elk stukje zodra het er is."""
    with _lock:
        _cancel.clear()
        _start()
        body = {"messages": messages, "max_tokens": max_tokens, "temperature": temperature, "stream": True,
                "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(f"{_url}/v1/chat/completions", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "Authorization": f"Bearer {_key}"})
        parts = []
        try:
            with urllib.request.urlopen(req, timeout=900) as r:
                for raw in r:
                    if _cancel.is_set():
                        raise LocalModelError("stopped by the user")
                    line = raw.decode("utf-8").strip()
                    if not line.startswith("data:") or line.endswith("[DONE]"):
                        continue
                    d = json.loads(line[5:])
                    if "error" in d:
                        raise LocalModelError(str(d["error"])[:300])
                    t = d["choices"][0]["delta"].get("content") if d.get("choices") else None
                    if t:
                        parts.append(t)
                        if on_token:
                            on_token(t)
        except urllib.error.HTTPError as e:
            raise LocalModelError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:300]}") from e
        except OSError as e:
            raise LocalModelError(f"no answer from the model: {e}") from e
    text = re.sub(r"<think>.*?</think>", "", "".join(parts), flags=re.S).strip()
    if not text:
        raise LocalModelError("empty answer")
    return text
