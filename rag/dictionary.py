"""Monier-Williams, A Sanskrit-English Dictionary (1899): opzoeken van een woord, en de uitleg bij de woorden van een vers.

Alleen lezen, volledig lokaal. De databank komt uit scripts/build_dictionary.py. De woorden van een vers komen uit de woordontleding
(rag/grammar.py), die machinewerk is: een woord kan dus bij een verkeerde grondvorm staan.
"""
import json
import re
import sqlite3
from difflib import SequenceMatcher

from .paths import ROOT
from .reference import fold

DB = ROOT / "data" / "reference" / "monier_williams.db"
FIELDS = ("id", "head", "parts", "page", "verb", "senses")
SHOWN = 60


def available() -> bool:
    return DB.exists()


def key(s: str) -> str:
    """Opzoeksleutel mét diakritische tekens; neusklanken voor een medeklinker gelijk (sāṃnidhya = sānnidhya)."""
    return re.sub(r"[ṅñṇnm](?=[kgcjṭḍtdpbn])", "ṃ", re.sub(r"[^a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ]", "", s.lower()))


class _Open:
    def __enter__(self):
        self.con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
        return self.con

    def __exit__(self, *_):
        self.con.close()


def _entry(row) -> dict:
    return {**dict(zip(FIELDS, row)), "senses": json.loads(row[5])}


def _exact(con, k: str) -> list[dict]:
    return [_entry(r) for r in con.execute(f"SELECT {', '.join(FIELDS)} FROM entries WHERE key = ? ORDER BY id", (k,))]


def _roots(stem: str) -> list[str]:
    """Mogelijke wortels van een causatief: sādhay -> sādh, darśay -> dṛś, pāyay -> pā."""
    s = stem[:-2]
    out = []
    if m := re.match(r"(.*?)(ār|ar|āv|āy|ā|e|o|ay)([^aāiīuūṛeo]*)$", s):
        a, v, z = m.groups()
        out += {"ār": [a + "ṛ" + z, a + "ar" + z], "ar": [a + "ṛ" + z], "āv": [a + "ū" + z, a + "u" + z], "āy": [a + "ā" + z, a + "ī" + z, a + "i" + z], "ā": [a + "a" + z],
                "e": [a + "i" + z], "o": [a + "u" + z], "ay": [a + "ī" + z]}[v]
    if len(s) > 6:
        out.append(s + "a")  # van een naamwoord: vyākhyānay
    if s.endswith("āp"):
        out.append(s[:-1])
    return [*out, s] if re.search(r"(?:ār|ar|e|o)[^aāiīuūṛeo]*$", s) else [s, *out]  # śoṣay -> śuṣ, maar sādhay -> sādh


def _look(con, lemma: str) -> tuple[str, list[dict]]:
    """(opmerking, trefwoorden) bij een grondvorm; de opmerking zegt waarom het trefwoord anders is dan het woord."""
    k = key(lemma)
    if (rows := _exact(con, k)) and any(s[1] for r in rows for s in r["senses"]):
        return "", rows
    if k.endswith("ay") and len(k) > 4:
        for r in _roots(k):
            if rows := [x for x in _exact(con, r) if x["verb"]] or _exact(con, r):
                return "causative of", rows
    other = {"kaścit": "ka", "kaṃcit": "ka", "enad": "ena", "kiṃtu": "kim", "kvacid": "kva", "kadācid": "kadā"}
    for x in [other.get(k)] + ([k[:-1] + "a", k[:-1]] if k[-1:] in "āī" else []) + ([k[:-3] + "aka"] if k.endswith("ikā") else []) \
            + ([k[:-3] + "a"] if k.endswith("ena") else []) + ([k[:-3] + "at"] if k.endswith("aṃt") else []) \
            + [k[:-len(e)] for e in ("tama", "tara", "vat", "mat", "tva", "tā", "ka") if k.endswith(e) and len(k) > len(e) + 2] + ([k[:-1]] if k[-1:] in "mḥ" else []) + ([k[:-1] + "s"] if k.endswith("ḥ") else []):
        if x and (rows := _exact(con, x)):
            return "from", rows
    return "", []


def _split(con, lemma: str) -> list[tuple[str, list[dict]]]:
    """Een samenstelling die niet als geheel in het woordenboek staat, in twee delen die er wel in staan."""
    k = key(lemma)
    for i in sorted(range(3, len(k) - 2), key=lambda i: abs(i - len(k) / 2)):
        a, b = k[:i], k[i:]
        if b[0] not in "ṃḥ" and (y := _exact(con, b)) and not all(e["verb"] for e in y) and (x := (_exact(con, a[:-1] + "s") if a[-1] == "ḥ" else []) or _exact(con, a)) \
                and not all(e["verb"] for e in x):
            return [(x[0]["head"], x), (y[0]["head"], y)]
    return []


def _sorted(rows: list[dict], verb: bool | None) -> list[dict]:
    """Bij een persoonsvorm eerst de werkwoorden, anders eerst de naamwoorden; daarna wie een medische betekenis heeft, dan wie de meeste betekenissen heeft.
    Zonder grammatica (verb = None) is het meestal een onverbuigbaar woord: na, vā, yathā."""
    return sorted(rows, key=lambda r: (bool(r["verb"]) != verb if verb is not None else not any(s[0].startswith("ind.") for s in r["senses"][:1]), not any(s[2] for s in r["senses"]), -len(r["senses"])))


def _meanings(r: dict) -> list[list]:
    """De betekenissen; bij een werkwoord zonder de lijst met vormen die eraan voorafgaat."""
    if not r["verb"]:
        return [s for s in r["senses"] if s[1]]
    out = []
    for g, t, m in r["senses"]:
        for part in t.split("\n"):
            part = part.strip(" ,;:")
            if out and part.startswith(("passive:", "causative:", "desiderative:", "intensive:")):
                break
            if x := re.search(r"(?:^|[\s(‘])(to (?!be found|see\b.{0,3}$)[a-z][^\n]*)", part):
                out.append([g, x[1], False])
    return out or [s for s in r["senses"] if s[1]]


def _bare(t: str) -> str:
    """Zonder de afleiding of verwijzing tussen haakjes waarmee een betekenis begint; het volledige trefwoord houdt ze."""
    while m := re.match(r"(?:\((?:[^()]|\([^()]*\))*\)|\[[^\]]*\])[\s,;:]*(?=.{3})", t):
        t = t[m.end():]
    return t


PICK = 5
BODY = re.compile(r"\b(?:semen|humou?rs?|menstru\w+|womb|uterus|f(?:o?e)tus|embryo|pregnan\w+|vulva|vagina|disease|medicin\w+|bile|phlegm)\b")


def _pick(senses: list[list]) -> list[list]:
    """Een keuze uit de betekenissen: eerst die uit medische teksten, dan die over het lichaam, dan de eerste van elk geslacht, dan de volgende."""
    full, gender = [], ""
    for g, t, m in senses:  # het geslacht staat enkel bij de eerste betekenis van een reeks
        first, gender = bool(g) or not full, g or gender
        if not re.match(r"(?:etc\. )?See |\W*$", t) or len(senses) == 1:
            t = _bare(t)
            full.append(("" if re.match(r"[mfn]\. ", t) else gender, t, m, first))
    order = [x for x in full if x[2]][:3] + [x for x in full if BODY.search(x[1])][:2] + [x for x in full if x[3]] + full
    return [[g, t if len(t) <= 260 else t[:250].rsplit(" ", 1)[0].rstrip("*,;") + " …", m] for g, t, m, _ in list(dict.fromkeys(order))[:PICK]]


def _short(rows: list[dict], limit: int = 3) -> list[dict]:
    """Per trefwoord een keuze uit de betekenissen."""
    out = []
    for r in rows:
        s = _meanings(r)
        if s and len(out) < limit and (pick := _pick(s)):  # soms enkel een vorm of verwijzing, zonder uitleg
            out.append({"id": f"mw{r['id']}", "head": r["head"], "senses": pick, "more": len(s) - len(pick)})
    return out


def explain(lemma: str, verb: bool | None = None) -> list[dict]:
    """[{"word", "note", "entries"}]: één keer, of per deel van een samenstelling of term; leeg als het woord niet te vinden is."""
    if not available() or not key(lemma):
        return []
    with _Open() as con:
        note, rows = _look(con, lemma)
        if rows:
            if found := _short(_sorted(rows, verb)):
                return [{"word": lemma, "note": f"{note} {rows[0]['head']}" if note else "", "entries": found}]
        if len(words := re.findall(r"[^\s\-]+", lemma)) > 1:  # een term uit de vertaling: "vāta doṣa"
            return [{"word": w, "note": "", "entries": _short(_sorted(r, None), 2)} for w in words[:4] if (r := _look(con, w)[1])]
        return [{"word": w, "note": "", "entries": _short(_sorted(r, None), 2)} for w, r in _split(con, lemma)]


def _plain(s: str) -> str:
    return re.sub(r"[ṃṅñṇm]", "n", re.sub(r"[^a-zāīūṛṝḷḹṅñṭḍṇśṣṃḥ]", "", s.lower()))


def tokens(text: str, lines: list[dict]) -> list[list]:
    """De getoonde tekst in stukjes [tekst, [nummers van woorden]]; de nummers tellen door over alle regels van de ontleding."""
    pieces = [[t, []] for t in re.findall(r"\s+|\S+", text)]
    at, base = 0, 0
    for line in lines:
        mine = []  # de stukjes tekst van deze regel, op volgorde
        for t in line["line"].split():
            p = _plain(t)
            if not p:
                continue
            j = next((j for j in range(at, min(len(pieces), at + 60)) if _plain(pieces[j][0]) == p), None)
            if j is not None:
                mine.append(j)
                at = j + 1
        a = [(c, j) for j in mine for c in _plain(pieces[j][0])]
        b = [(c, w) for w, x in enumerate(line["words"]) for c in _plain(x["form"] or x["lemma"])]
        votes: dict[int, dict[int, int]] = {}
        for m in SequenceMatcher(None, [c for c, _ in a], [c for c, _ in b], autojunk=False).get_matching_blocks():
            for i in range(m.size):
                v = votes.setdefault(b[m.b + i][1], {})
                v[a[m.a + i][1]] = v.get(a[m.a + i][1], 0) + 1
        for w, v in sorted(votes.items()):
            pieces[max(v, key=v.get)][1].append(base + w)
        base += len(line["words"])
    return pieces


def search(q: str) -> dict:
    """Trefwoorden: eerst precies (ook met diakritische tekens), dan wat zo begint; vindt het niets, dan de Engelse uitleg."""
    q = q.strip()
    k = fold(q)
    if not available() or len(k) < 1:
        return {"rows": [], "total": 0}
    with _Open() as con:
        n = con.execute("SELECT count(*) FROM entries WHERE folded >= ? AND folded < ?", (k, k + "\uffff")).fetchone()[0]
        rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM entries WHERE folded >= ? AND folded < ? ORDER BY folded != ?, key != ?, length(folded), id LIMIT {SHOWN}",
                           (k, k + "\uffff", k, key(q))).fetchall()
        english = False
        if not rows and len(q) > 3:
            rows = con.execute(f"SELECT {', '.join(FIELDS)} FROM entries WHERE senses LIKE ? ORDER BY length(senses) LIMIT {SHOWN}", (f"%{q}%",)).fetchall()
            n, english = len(rows), True
    return {"rows": _short([_entry(r) for r in rows], SHOWN), "total": n, "english": english}


def entry(entry_id: str) -> dict | None:
    if not available():
        return None
    with _Open() as con:
        row = con.execute(f"SELECT {', '.join(FIELDS)} FROM entries WHERE id = ?", (int(entry_id[2:]),)).fetchone()
    return {**_entry(row), "id": entry_id} if row else None
