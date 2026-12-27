"""Verbeteringen en feedback van de onderzoeker naar Tess sturen: naar een aparte, besloten GitHub-repo.

Alleen na uitdrukkelijke toestemming op de pagina "Send feedback" (settings.json: "on"). Daarna hoogstens één keer per dag, bij het openen
van een gesprek, of met de knop "Send now". Wat gaat mee: de vier logboeken hieronder en een leesbaar overzicht (README.md). Wat nooit meegaat:
gesprekken, artikelen en sleutels.

De GitHub-sleutel (fine-grained, enkel voor deze ene repo) staat in de gegevensmap en gaat nooit terug naar de browser. Is de repo openbaar,
dan wordt er niets gestuurd. Elke afzender heeft een eigen map. De logboeken groeien alleen aan; GitHub bewaart elke vorige versie.

Testen zonder GitHub: VAIDYABOT_SHARE_API = adres van een nagebootste api.
"""
import base64
import hashlib
import json
import os
import re
import ssl
import threading
import unicodedata
import urllib.error
import urllib.request
from datetime import datetime

from .paths import CORRECTIONS, FEEDBACK, NOTES, TERMS, USER_DATA

REPO = "TessDejaeghere/VaidyaBot-feedback"
API = os.environ.get("VAIDYABOT_SHARE_API", "https://api.github.com").rstrip("/") + f"/repos/{REPO}"
FOLDER = USER_DATA / "sharing"
SETTINGS, TOKEN = FOLDER / "settings.json", FOLDER / "github_key.txt"
LOGS = {"corrections.jsonl": CORRECTIONS, "source_ratings.jsonl": FEEDBACK, "notes.jsonl": NOTES, "glossary.jsonl": TERMS}
KEY = re.compile(r"github_pat_[A-Za-z0-9_]{20,}")  # alleen het soort sleutel dat tot één repo beperkt kan worden
SECRET = re.compile(rb"github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|(?<![A-Za-z])sk-[A-Za-z0-9_\-]{20,}|hf_[A-Za-z0-9]{20,}")
SHOWN = 400  # zoveel regels in het overzicht; de logboeken zijn volledig
_lock = threading.Lock()


class ShareError(Exception):
    """Met een code: "key", "access", "public", "offline" of "failed"."""


def settings() -> dict:
    try:
        return json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path, text: str) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _set(**changes) -> dict:
    s = {**settings(), **changes}
    _write(SETTINGS, json.dumps(s, ensure_ascii=False, indent=1))
    return s


def _token() -> str:
    try:
        m = KEY.search(TOKEN.read_text(encoding="utf-8"))
    except OSError:
        return ""
    return m.group(0) if m else ""


def _logs() -> dict[str, bytes]:
    """Volledige regels van elk logboek dat bestaat; een sleutel die per ongeluk in een notitie staat, gaat eruit."""
    out = {}
    for name, path in LOGS.items():
        if path.exists() and (data := path.read_bytes()).strip():
            out[name] = SECRET.sub(b"[key removed]", data)
    return out


def _count(data: bytes) -> int:
    return sum(1 for line in data.splitlines() if line.strip())


def status() -> dict:
    s, now = settings(), {n: _count(d) for n, d in _logs().items()}
    sent = s.get("sent", {})
    return {"on": bool(s.get("on")), "name": s.get("name", ""), "hasKey": bool(_token()), "last": s.get("last"), "error": s.get("error"),
            "waiting": sum(max(0, n - sent.get(k, 0)) for k, n in now.items())}


# -- GitHub ----------------------------------------------------------------------
def _call(method: str, path: str, token: str, body: dict | None = None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": "VaidyaBot", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=30, context=ssl.create_default_context() if API.startswith("https") else None) as r:
            return json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        if e.code == 404 and path.startswith("/contents/"):
            return None  # deze map bestaat nog niet
        raise ShareError({401: "key", 403: "access", 404: "access"}.get(e.code, "failed")) from e
    except (OSError, ValueError) as e:
        raise ShareError("offline") from e


def _slug(name: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", name.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40] or "researcher"


def _check(token: str) -> None:
    if _call("GET", "", token).get("private") is not True:
        raise ShareError("public")


def send(searcher=None) -> dict:
    """Alles wat veranderd is versturen. Zonder toestemming gebeurt er niets. Geeft status()."""
    with _lock:
        s, token = settings(), _token()
        if not s.get("on") or not token:
            return status()
        try:
            _check(token)
            logs = _logs()
            folder, counts = _slug(s["name"]), {n: _count(d) for n, d in logs.items()}
            there = {f["name"]: f["sha"] for f in _call("GET", f"/contents/{folder}", token) or []}
            files = {n: d for n, d in logs.items() if there.get(n) != hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest()}
            if files:
                new = {n: counts[n] - s.get("sent", {}).get(n, 0) for n in files}
                what = ", ".join(f"{n.split('.')[0].replace('_', ' ')} +{c}" if c > 0 else n.split(".")[0].replace("_", " ") for n, c in new.items())
                files["README.md"] = SECRET.sub(b"[key removed]", overview(s["name"], searcher).encode())  # als laatste
                for name, data in files.items():
                    body = {"message": f"{s['name']}: {what}", "content": base64.b64encode(data).decode(), **({"sha": there[name]} if name in there else {})}
                    if _call("PUT", f"/contents/{folder}/{name}", token, body) is None:
                        raise ShareError("access")
            _set(last=datetime.now().isoformat(timespec="seconds"), sent=counts, error=None)
        except ShareError as e:
            _set(error=str(e))
        return status()


def daily(get_searcher) -> None:
    """Bij het openen van een gesprek: hoogstens één geslaagde verzending per dag."""
    s = settings()
    if s.get("on") and _token() and (s.get("last") or "")[:10] != datetime.now().date().isoformat():
        try:
            searcher = get_searcher()
        except Exception:  # noqa: BLE001: het overzicht toont dan nummers in plaats van namen
            searcher = None
        send(searcher)


def turn_on(name: str, key: str = "") -> str:
    """Toestemming bewaren. Geeft "ok", of een code als de sleutel niet bruikbaar is; dan blijft alles zoals het was."""
    name = re.sub(r"\s+", " ", name).strip()[:60]
    if not name:
        return "name"
    if key.strip():
        if not (m := KEY.search(key)):
            return "format"
        try:
            _check(m.group(0))
        except ShareError as e:
            return str(e)
        _write(TOKEN, m.group(0) + "\n")
    if not _token():
        return "format"
    _set(on=True, name=name, agreed=datetime.now().isoformat(timespec="seconds"), error=None)
    return "ok"


def turn_off() -> None:
    _set(on=False, error=None)


# -- leesbaar overzicht ------------------------------------------------------------
def _when(ts: str) -> datetime:
    try:
        return datetime.fromisoformat(ts).astimezone()  # zonder tijdzone: plaatselijke tijd
    except (TypeError, ValueError):
        return datetime.fromtimestamp(0).astimezone()


def _quote(text) -> str:
    text = str(text or "").replace("&", "&amp;").replace("<", "&lt;")
    return "\n".join(f"  > {line.strip()}" for line in text.splitlines() if line.strip()) or "  > (empty)"


def overview(name: str, searcher=None) -> str:
    from .answer import citation

    def rows(path) -> list[dict]:
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []

    def place(i: str) -> str:
        try:
            r = searcher.by_id(i) if searcher else None
        except Exception:  # noqa: BLE001
            r = None
        return f"{citation(r)} (`{i}`)" if r else f"`{i}`"

    items: list[tuple[datetime, str]] = []
    field = {"en": "Translation", "nl": "Dutch translation", "text_iast": "Sanskrit"}
    for r in rows(CORRECTIONS):
        f, st, note = r.get("field"), r.get("status", "verbeterd"), f"\n  Note: {r['note']}" if r.get("note") else ""
        if f == "melding":
            text = f"🚩 **Wrong reference reported**: {place(r['id'])}\n{_quote(r.get('new'))}"
        elif f == "editie":
            text = f"🔍 **Choice between text versions**: {place(r['id'])}: {r.get('new') or 'choice removed'}{note}"
        elif st == "teruggezet":
            text = f"↩️ **{field.get(f, f)} put back** to the machine version: {place(r['id'])}{note}"
        else:
            verb = "approved" if st == "goedgekeurd" else "corrected"
            old = f"\n\n  Before:\n\n{_quote(r['old'])}" if verb == "corrected" and r.get("old") else ""
            text = f"✏️ **{field.get(f, f)} {verb}**: {place(r['id'])}{old}\n\n  {'Now' if old else 'Text'}:\n\n{_quote(r.get('new'))}{note}"
        items.append((_when(r.get("ts")), text))
    for r in rows(FEEDBACK):
        items.append((_when(r.get("ts")), f"{'👍 **Relevant source**' if r.get('relevant') else '👎 **Source not relevant**'}: {place(r['id'])}, for the question:\n{_quote(r.get('query'))}"))
    known: dict[str, dict] = {}
    kinds = {"passage": "Missed passage", "remark": "Remark on an answer", "rule": "General rule"}
    for r in rows(NOTES):
        n = known[r["note_id"]] = {**known.get(r["note_id"], {}), **r}
        kind = kinds.get(n.get("kind"), "Note")
        if r.get("deleted"):
            text = f"🗑 **{kind} deleted**:\n{_quote(n.get('text') or n.get('question'))}"
        else:
            verses = "\n  Verses: " + "; ".join(place(i) for i in n["passages"]) if n.get("passages") else ""
            asked = f"\n\n  With the question:\n\n{_quote(n['question'])}" if n.get("question") else ""
            text = f"📝 **{kind}{'' if 'kind' in r else ' changed'}**{verses}" + (f"\n{_quote(n['text'])}" if n.get("text") else "") + asked
        items.append((_when(r.get("ts")), text))
    for r in rows(TERMS):
        term = r.get("term") or r.get("id")
        if r.get("retracted") or r.get("hidden"):
            text = f"📖 **Glossary: {'change undone' if r.get('retracted') else 'term deleted'}**: {term}"
        else:
            text = f"📖 **Glossary: term added or changed**: {term}: {r.get('nl') or 'no meaning given'}" + (f" (spellings: {', '.join(r['variants'])})" if r.get("variants") else "")
        items.append((_when(r.get("ts")), text))

    items = sorted(reversed(items), key=lambda x: x[0], reverse=True)  # ook binnen dezelfde seconde het nieuwste eerst
    out = [f"# Feedback from {name}", f"Newest first. Updated {datetime.now():%d-%m-%Y %H:%M}. {len(items)} entries"
           + (f"; the latest {SHOWN} are shown, the `.jsonl` files have all of them." if len(items) > SHOWN else "."),
           "Verse names and texts come from VaidyaBot. To see only what is new: **History**, at the top right."]
    day = None
    for when, text in items[:SHOWN]:
        if day != (day := when.date()):
            out.append(f"## {when:%d-%m-%Y}" if when.year > 1971 else "## Date unknown")
        out.append(f"- {text}")
    return "\n\n".join(out) + "\n"
