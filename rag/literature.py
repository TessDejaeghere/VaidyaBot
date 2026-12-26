"""Leestips bij een antwoord: secundaire literatuur uit een vaste lijst, de bibliografie van Dominik Wujastyk (CC0).

Zoals bij Dharmamitra zoeken we op betekenis en tonen we alleen iets bij een goede match. Een snel model kiest uit de gevonden titels
en geeft enkel hun nummers terug: het kan dus geen literatuur verzinnen. VaidyaBot heeft de werken zelf niet gelezen.
Alleen online: met het kleine offline zoekmodel (e5) kwamen er te veel titels die niet bij de vraag pasten.
"""
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

import numpy as np

from .openrouter import chat

FOLDER = Path(__file__).resolve().parent.parent / "data" / "literature"
MODEL = "anthropic/claude-haiku-5.5"
DIMS = 1024  # van de online vectoren volstaat het begin; dat houdt het bestand klein
POOL, MAX = 40, 5
PROMPT = """A researcher (PhD on gynaecology and reproductive medicine in ancient India) asked a question about the Carakasaṃhitā, \
Suśrutasaṃhitā and Aṣṭāṅgahṛdaya. Below are titles from a bibliography. Choose the scholarly works ABOUT this subject that are worth reading \
next, at most 5, the most relevant first.

- Choose a title only if it clearly deals with the subject of the question, or is a standard study of that subject in Indian medicine. \
Fewer is better than padding; none is a good answer.
- Judge by the title, keywords and place of publication only. Do not choose editions or plain translations of the three Sanskrit works.
- Prefer studies of ancient India to modern medicine, Europe or China.

Reply with only the numbers, separated by commas, or NONE."""


@lru_cache(maxsize=1)
def _load() -> tuple[list[dict], np.ndarray] | None:
    items, vectors = FOLDER / "items.json", FOLDER / "emb_openai.npy"
    if not items.exists() or not vectors.exists():
        return None
    return json.loads(items.read_text(encoding="utf-8")), np.load(vectors).astype(np.float32)


def candidates(question: str, searcher, limit: int = POOL) -> list[dict]:
    if not (data := _load()):
        return []
    items, m = data
    qv = searcher.query_vec(question, "openai")[:m.shape[1]]
    sims = m @ (qv / np.linalg.norm(qv))
    return [items[i] for i in np.argsort(-sims)[:limit]]


def by_ids(ids: list[str]) -> list[dict]:
    file = FOLDER / "items.json"
    known = {r["id"]: r for r in json.loads(file.read_text(encoding="utf-8"))} if ids and file.exists() else {}
    return [known[i] for i in ids if i in known]


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))


@lru_cache(maxsize=1)
def _catalogue() -> list[tuple[str, dict]]:
    """(doorzoekbare tekst, werk), de nieuwste eerst."""
    file = FOLDER / "items.json"
    items = json.loads(file.read_text(encoding="utf-8")) if file.exists() else []
    items.sort(key=lambda r: _plain(r["who"]))
    items.sort(key=lambda r: max(map(int, re.findall(r"\d{4}", r["year"])), default=0), reverse=True)
    return [(_plain(" ".join([r["citation"], *r["keywords"]])), r) for r in items]


def browse(query: str = "", start: int = 0, limit: int = 50) -> dict:
    """De hele lijst bekijken of doorzoeken; accenten zijn niet nodig en elk woord moet voorkomen."""
    words = _plain(query).split()
    found = [r for text, r in _catalogue() if all(w in text for w in words)]
    rows = []
    for r in found[start:start + limit]:
        text, url = link(r)
        rows.append({"id": r["id"], "citation": (r["citation"].replace(r["url"], "") if r["url"] else r["citation"]).strip(), "link": text, "url": url})
    return {"rows": rows, "found": len(found), "all": len(_catalogue())}


def link(r: dict) -> tuple[str, str]:
    """(tekst, adres): het werk zelf, of anders een zoekopdracht op de titel."""
    return ("open", r["url"]) if r["url"] else ("find", f"https://scholar.google.com/scholar?q={quote_plus(r['title'][:150] + ' ' + r['who'].split()[-1])}")


def as_markdown(items: list[dict]) -> str:
    lines = []
    for r in items:
        text, url = link(r)
        citation = re.sub(r"([*_\[\]<>])", r"\\\1", r["citation"].replace(r["url"], "").strip() if r["url"] else r["citation"])
        lines.append(f"- {citation} [{text}]({url})")
    return "\n".join(["*from the bibliography of Dominik Wujastyk, chosen by title. VaidyaBot has not read these works.*\n", *lines])


def further_reading(question: str, searcher) -> tuple[list[dict], float]:
    """(hoogstens 5 titels, kosten). Leeg als er niets goeds is of als het niet lukt: het antwoord gaat altijd voor."""
    try:
        found = candidates(question, searcher)
        if not found:
            return [], 0.0
        listing = "\n".join(f"{i}. {r['who'][:60]} ({r['year']}). {r['title'][:220]}. {r['in'][:90]} [{r['type']}; {', '.join(r['keywords'][:6])}]"
                            for i, r in enumerate(found, 1))
        text, cost = chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": f"QUESTION: {question}\n\nTITLES:\n{listing}"}],
                          model=MODEL, max_tokens=1500)  # het model denkt eerst na
        numbers = dict.fromkeys(int(n) for n in re.findall(r"\d+", text))
        return [found[n - 1] for n in numbers if 1 <= n <= len(found)][:MAX], cost
    except Exception:  # noqa: BLE001: een extraatje, geen voorwaarde
        return [], 0.0
