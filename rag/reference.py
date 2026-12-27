"""Naslagwerk bij de verzen: plantenglossarium (Singh & Chunekar 1972). Het woordenboek staat in rag/dictionary.py.

Alleen lezen, volledig lokaal. De databank komt uit scripts/build_glossaries.py; zonder databank (oudere installatie) is alles gewoon leeg.
how per vindplaats: word (het woord staat in het genoemde vers), moved (het staat in een vers vlakbij: andere uitgave, ander nummer),
number (het nummer bestaat bij ons, maar het woord is er niet gevonden), "" (tekst of vers niet in VaidyaBot).
"""
import re
import sqlite3
import unicodedata

from .paths import ROOT

DB = ROOT / "data" / "reference" / "glossaries.db"
FIELDS = "id, book, iast, deva, sure, gender, botanical, also, page, scan, parent"
SHOWN = 60


def available() -> bool:
    return DB.exists()


def fold(s: str) -> str:
    """Zoeksleutel: zonder diakritische tekens, en gelijk voor asrigdara/asṛgdara, shatavari/śatāvarī."""
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", s.replace("sh", "s").replace("ch", "c").replace("ri", "r"))


def _rows(sql: str, args=()) -> list[dict]:
    if not available():
        return []
    con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    try:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def at_verse(verse_id: str) -> list[dict]:
    """Planten die bij dit vers horen; alleen als het woord echt in het vers staat."""
    out: list[dict] = []
    for r in _rows(f"SELECT {', '.join('e.' + f for f in FIELDS.split(', '))}, c.place, c.how FROM cites c JOIN entries e ON e.id = c.entry "
                   "WHERE c.verse = ? AND c.how IN ('word', 'moved') ORDER BY e.rowid", (verse_id,)):
        if all(x["id"] != r["id"] for x in out):
            out.append(r)
    return out


def plant(word: str) -> dict | None:
    """De plant met precies deze naam (zonder diakritische tekens vergeleken, dus alleen als er maar één is)."""
    rows = _rows(f"SELECT {FIELDS} FROM entries WHERE folded LIKE ? LIMIT 2", (f"%|{fold(word)}|%",)) if len(fold(word)) > 2 else []
    return rows[0] if len(rows) == 1 else None


def search(q: str, book: str = "sc") -> dict:
    """Trefwoorden: eerst precies, dan wat zo begint, dan wat het bevat; plantnamen ook op hun botanische naam."""
    q = q.strip()
    k = fold(q)
    if re.search(r"[\u0900-\u097f]", q):
        where, args, order = "deva LIKE ?", [f"%{q}%"], "length(deva)"
    elif len(k) < 2:
        return {"rows": [], "total": 0}
    else:
        where, args = "(folded LIKE ? OR botanical LIKE ? OR also LIKE ?)", [f"%{k}%", f"%{q}%", f"%{q}%"]
        order = f"CASE WHEN folded LIKE '%|{k}|%' THEN 0 WHEN folded LIKE '%|{k}%' THEN 1 WHEN folded LIKE '%{k}%' THEN 2 ELSE 3 END, length(iast)"  # k: enkel a-z0-9
    total = _rows(f"SELECT count(*) n FROM entries WHERE book = ? AND {where}", [book, *args])
    return {"rows": _rows(f"SELECT {FIELDS}, (SELECT count(*) FROM cites WHERE entry = entries.id) cited FROM entries WHERE book = ? AND {where} "
                          f"ORDER BY {order}, rowid LIMIT {SHOWN}", [book, *args]), "total": total[0]["n"] if total else 0}


def entry(entry_id: str) -> dict | None:
    rows = _rows(f"SELECT {FIELDS} FROM entries WHERE id = ?", (entry_id,))
    if not rows:
        return None
    r = rows[0]
    up = _rows("SELECT id, iast FROM entries WHERE id = ?", (r["parent"],)) if r["parent"] else []
    return {**r, "under": up[0] if up else None, "below": _rows("SELECT id, iast FROM entries WHERE parent = ? ORDER BY rowid LIMIT 200", (entry_id,)),
            "cites": _rows("SELECT text, place, by, verse, how FROM cites WHERE entry = ? ORDER BY n", (entry_id,))}
