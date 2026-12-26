"""Tekstversies naast elkaar: eTexts tegenover de SARIT-tekst, vers per vers.

De koppeling staat klaar in data/compare/*.jsonl (gemaakt door scripts/compare_editions.py).
De keuzes van de onderzoeker gaan naar hetzelfde logboek als de andere correcties (veld "editie").
"""
import json
import re
from collections import defaultdict
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

from .corrections import history, read_log, save_correction

ROOT = Path(__file__).resolve().parent.parent
WORKS = {"sushruta": "Suśrutasaṃhitā", "caraka": "Carakasaṃhitā", "astangahrdaya": "Aṣṭāṅgahṛdaya"}
CHOICES = {"etexts": "eTexts correct", "sarit": "SARIT correct", "variant": "genuine variant"}
NUM = re.compile(r"\|+\s*\d*(?:\s*[-–]\s*\d+)?\s*\|*|\b\d+[a-f]{1,4}\b")


def letters(t: str) -> tuple[str, list[int]]:
    """(genormaliseerde letters, positie van elke letter in t). Nasalen, avagraha en leestekens tellen niet."""
    t = t.lower()
    for m in list(NUM.finditer(t)) + list(re.finditer(r"\([^()]*\)", t)):
        t = t[:m.start()] + " " * (m.end() - m.start()) + t[m.end():]
    out, pos = [], []
    for i, c in enumerate(t):
        if not c.isalpha():
            continue
        if c == "a" and re.search(r"['’+]\s*$", t[max(0, i - 3):i]):  # 'pi = 'api = o+api
            continue
        out.append("m" if c in "ṃṁṅñṇnm" else c)
        pos.append(i)
    return "".join(out), pos


def _word(t: str, pos: list[int], i: int, j: int) -> tuple[int, int]:
    """Letters i..j uitgebreid tot hele woorden; een lege plek tussen twee woorden blijft leeg."""
    if not pos:
        return 0, 0
    if i == j:
        if i in (0, len(pos)):
            p = pos[0] if i == 0 else len(t)
            return p, p
        if any(c.isspace() for c in t[pos[i - 1]:pos[i]]):
            return pos[i], pos[i]
        lo, hi = pos[i - 1], pos[i]
    else:
        lo, hi = pos[i], pos[j - 1] + 1
    while lo and not t[lo - 1].isspace():
        lo -= 1
    while hi < len(t) and not t[hi].isspace():
        hi += 1
    return lo, hi


def spans(a: str, b: str) -> list[tuple[tuple[int, int], tuple[int, int]]]:
    """Plaatsen waar de letters echt verschillen, als hele woorden in a en in b."""
    (x, px), (y, py) = letters(a), letters(b)
    out: list = []
    for op, i1, i2, j1, j2 in SequenceMatcher(None, x, y, autojunk=False).get_opcodes():
        if op == "equal":
            continue
        p, q = _word(a, px, i1, i2), _word(b, py, j1, j2)
        if out and (p[0] < out[-1][0][1] or q[0] < out[-1][1][1]):
            u, v = out[-1]
            out[-1] = ((min(u[0], p[0]), max(u[1], p[1])), (min(v[0], q[0]), max(v[1], q[1])))
        else:
            out.append((p, q))
    return out


def _segments(t: str, marks: list[tuple[int, int]]) -> list[list]:
    """[[tekst, verschilt?], ...]; samen altijd exact de volledige tekst."""
    out, at = [], 0
    for lo, hi in marks:
        if hi <= lo:
            continue
        if lo > at:
            out.append([t[at:lo], False])
        out.append([t[lo:hi], True])
        at = hi
    if at < len(t):
        out.append([t[at:], False])
    return out


def _jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


@lru_cache(maxsize=None)
def _rows(work: str) -> tuple[dict, ...]:
    return tuple(_jsonl(ROOT / "data" / "compare" / f"{work}.jsonl"))


@lru_cache(maxsize=None)
def _texts(work: str, side: str) -> dict[str, dict]:
    """{id: record + volgnummer}, zonder commentaren."""
    folder = "corpus_etexts" if side == "etexts" else "corpus"
    recs = (r for r in _jsonl(ROOT / "data" / folder / f"{work}.jsonl") if not r["is_commentary"])
    return {r["id"]: {**r, "n": n} for n, r in enumerate(recs)}


@lru_cache(maxsize=None)
def _by_etexts() -> dict[str, dict]:
    return {r["etexts"]: r for w in WORKS for r in _rows(w) if r["etexts"]}


def pair_id(row: dict) -> str:
    """Eigen sleutel per paar: dezelfde nummers wijzen in de twee versies soms andere verzen aan."""
    return f"vgl:{row['etexts'] or ''}|{row['huidig'] or ''}"


def available() -> bool:
    return any(_rows(w) for w in WORKS)


def has_pair(pid: str) -> bool:
    return pid in _by_etexts()


def _chapter_of(row: dict) -> tuple[int, int]:
    _, s, c, *_ = (row["etexts"] or row["huidig"]).split(".")
    return int(s), int(c)


def _choices(log: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for r in log:
        if r["field"] == "editie":
            if r.get("status") == "teruggezet":
                out.pop(r["id"], None)
            else:
                out[r["id"]] = {"choice": r["new"], "note": r.get("note", ""), "ts": r["ts"], "by": r.get("by", "")}
    return out


def _view(work: str, row: dict, chosen: dict[str, dict]) -> dict:
    e = _texts(work, "etexts").get(row["etexts"]) if row["etexts"] else None
    s = _texts(work, "sarit").get(row["huidig"]) if row["huidig"] else None
    a, b = (e or {}).get("text_iast", ""), (s or {}).get("text_iast", "")
    marks = spans(a, b) if row["kind"] == "variant" else []
    kind = "colofon" if e and not s and "colofon" in row["etexts"] else row["kind"]
    out = {"id": pair_id(row), "kind": "alleen SARIT" if kind == "alleen huidig" else kind,
           "e": _segments(a, [p for p, _ in marks]), "s": _segments(b, [q for _, q in marks]),
           "eRef": e and f"{e['chapter_n']}.{e['passage']}", "sRef": s and f"{s['chapter_n']}.{s['passage']}",
           "n": len(marks), "chosen": chosen.get(pair_id(row))}
    if s and not s["edition"].startswith("SARIT"):
        out["sNote"] = "This verse was missing in SARIT and comes from e-Suśruta."
    return out


def verse(pid: str) -> dict | None:
    """Eén vers, opgezocht via het nummer dat de app nu gebruikt."""
    row = _by_etexts().get(pid)
    if not row:
        return None
    work = pid.split(".")[0]
    s, c = _chapter_of(row)
    return {"mode": "vers", "work": work, "section": s, "chapter": c,
            "rows": [_view(work, row, _choices(read_log()))]}


@lru_cache(maxsize=None)
def toc() -> dict[str, dict]:
    """{werk: {"title", "sections": [[nummer, naam, [hoofdstukken]]]}}"""
    out = {}
    for w, title in WORKS.items():
        chapters, names = defaultdict(set), {}
        for r in _rows(w):
            s, c = _chapter_of(r)
            chapters[s].add(c)
        for r in _texts(w, "etexts").values():
            names.setdefault(r["section_n"], r["section"])
        if chapters:
            out[w] = {"title": title, "sections": [[s, names.get(s, str(s)), sorted(chapters[s])] for s in sorted(chapters)]}
    return out


def chapter(work: str, section: int, ch: int) -> dict:
    """Een heel hoofdstuk in leesvolgorde."""
    E, S = _texts(work, "etexts"), _texts(work, "sarit")
    rows = [r for r in _rows(work) if _chapter_of(r) == (section, ch)]
    # verzen die alleen in SARIT staan, komen na het gekoppelde vers dat er in SARIT aan voorafgaat
    anchors = sorted((S[r["huidig"]]["n"], E[r["etexts"]]["n"]) for r in rows if r["etexts"] and r["huidig"])

    def order(r: dict) -> tuple:
        if r["etexts"]:
            return E[r["etexts"]]["n"], 0, 0
        n = S[r["huidig"]]["n"]
        return max((e for s, e in anchors if s < n), default=-1), 1, n

    chosen = _choices(read_log())
    return {"mode": "hoofdstuk", "work": work, "section": section, "chapter": ch,
            "rows": [_view(work, r, chosen) for r in sorted(rows, key=order)]}


def save_choice(pid: str, choice: str, note: str = "", by: str = "onderzoeker") -> dict:
    """Bewaar een keuze uit CHOICES; choice "" maakt de keuze ongedaan."""
    if choice and choice not in CHOICES:
        raise ValueError(f"onbekende keuze: {choice}")
    e, s = pid.removeprefix("vgl:").split("|")
    work = (e or s).split(".")[0]
    row = next((r for r in _rows(work) if pair_id(r) == pid), None)
    if row is None:
        raise ValueError(f"onbekend verspaar: {pid}")
    previous = _choices(read_log()).get(pid)
    return save_correction(
        pid, "editie", choice, note, by=by, old=previous["choice"] if previous else None,
        status="gekozen" if choice else "teruggezet",
        texts={"etexts": _texts(work, "etexts").get(e, {}).get("text_iast"),
               "sarit": _texts(work, "sarit").get(s, {}).get("text_iast")})


__all__ = ["CHOICES", "WORKS", "available", "chapter", "has_pair", "history", "letters", "save_choice", "spans", "toc", "verse"]
