"""Minimal OpenRouter client with retries.

Key: environment variable OPENROUTER_API_KEY (hosted, e.g. a Hugging Face Space secret),
otherwise openrouter_key.txt in the user's data folder (filled in through the app) or next to the app."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

from .paths import USER_DATA

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://openrouter.ai/api/v1"


KEY = re.compile(r"sk-or-[A-Za-z0-9\-_]{16,}")
OWN_KEY = USER_DATA / "openrouter_key.txt"  # hier overleeft de sleutel een update


class NoKey(RuntimeError):
    pass


def api_key() -> str:
    env = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env:
        return env
    for f in (OWN_KEY, ROOT / "openrouter_key.txt"):
        if f.exists() and (m := KEY.search(f.read_text(encoding="utf-8-sig", errors="ignore"))):
            return m.group(0)
    raise NoKey("no OpenRouter key")


def has_key() -> bool:
    try:
        return bool(api_key())
    except NoKey:
        return False


def save_key(text: str) -> str:
    """Eigen sleutel nakijken bij OpenRouter en bewaren. Geeft "ok", "unchecked" (geen verbinding), "invalid" of "format"."""
    m = KEY.search(text)
    if not m:
        return "format"
    result = "ok"
    try:
        req = urllib.request.Request(f"{BASE}/key", headers={"Authorization": f"Bearer {m.group(0)}"})
        urllib.request.urlopen(req, timeout=15).close()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return "invalid"  # een werkende oude sleutel blijft dan staan
        result = "unchecked"
    except OSError:
        result = "unchecked"
    OWN_KEY.parent.mkdir(parents=True, exist_ok=True)
    tmp = OWN_KEY.with_name(OWN_KEY.name + ".tmp")
    tmp.write_text(m.group(0) + "\n", encoding="utf-8")
    os.replace(tmp, OWN_KEY)
    return result


def _open(path: str, payload: dict, retries: int = 5, timeout: int = 180):
    """Verbinding met antwoord, met nieuwe pogingen bij drukte of een haperende verbinding."""
    body = json.dumps(payload).encode()
    for attempt in range(retries):
        req = urllib.request.Request(
            f"{BASE}/{path}", data=body,
            headers={"Authorization": f"Bearer {api_key()}",
                     "Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as e:
            code = getattr(e, "code", None)
            if code is not None and code not in (429, 500, 502, 503, 504):
                raise RuntimeError(f"{path}: HTTP {code}: {e.read().decode()[:300]}") from e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"{path}: still failing after {retries} retries")


def post(path: str, payload: dict, **k) -> dict:
    with _open(path, payload, **k) as r:
        return json.load(r)


def embed(texts: list[str], model: str = "openai/text-embedding-3-large") -> tuple[list[list[float]], float]:
    r = post("embeddings", {"model": model, "input": texts})
    vecs = [d["embedding"] for d in sorted(r["data"], key=lambda d: d["index"])]
    return vecs, r.get("usage", {}).get("cost", 0.0)


def chat(messages: list[dict], model: str = "anthropic/claude-sonnet-4.5",
         max_tokens: int = 4096, temperature: float = 0.0, on_token=None) -> tuple[str, float]:
    """(tekst, kosten). Met on_token komt elk stukje tekst door zodra het er is; een fout uit on_token
    (stopknop) sluit de verbinding, zodat het schrijven ook bij de dienst stopt."""
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
    if on_token is None:
        r = post("chat/completions", payload)
        return r["choices"][0]["message"]["content"], r.get("usage", {}).get("cost", 0.0)
    parts, cost, done = [], 0.0, False
    with _open("chat/completions", payload | {"stream": True, "usage": {"include": True}}) as r:
        for raw in r:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):  # lege regels en ": OPENROUTER PROCESSING"
                continue
            if line.endswith("[DONE]"):
                done = True
                break
            d = json.loads(line[5:])
            if d.get("error"):
                raise RuntimeError(f"stream interrupted: {str(d['error'])[:300]}")
            cost = (d.get("usage") or {}).get("cost") or cost
            t = (d["choices"][0].get("delta") or {}).get("content") if d.get("choices") else None
            if t:
                parts.append(t)
                on_token(t)
    if not done or not parts:
        raise ConnectionError("stream interrupted: the answer is not complete")
    return "".join(parts), cost
