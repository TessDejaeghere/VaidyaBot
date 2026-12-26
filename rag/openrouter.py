"""Minimal OpenRouter client with retries.

Key: environment variable OPENROUTER_API_KEY (hosted, e.g. a Hugging Face Space secret),
otherwise openrouter_key.txt in the user's data folder or next to the app (local installation)."""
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


def api_key() -> str:
    env = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if env:
        return env
    own = USER_DATA / "openrouter_key.txt"  # hier overleeft de sleutel een update
    text = (own if own.exists() else ROOT / "openrouter_key.txt").read_text()
    m = re.search(r"sk-or-[A-Za-z0-9\-_]+", text)
    if not m:
        raise RuntimeError("no sk-or- key found in openrouter_key.txt")
    return m.group(0)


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
