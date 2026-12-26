"""Het glossarium: de oorspronkelijke lijst van de onderzoeker (data/lexicon.json, blijft onaangeroerd) met zijn eigen wijzigingen erover.

Elke wijziging is een nieuwe regel in lexicon_additions.jsonl; de laatste regel per id telt, dus niets gaat verloren:
  {"id", "term", "variants", "nl"}   toegevoegde term, of een aangepaste term uit de lijst (id = de term zoals die er eerst stond)
  {"id", "hidden": true}             term uit de lijst verwijderd
  {"id", "retracted": true}          wijziging ongedaan: eigen term weg, of de term uit de lijst weer zoals hij was
"nl" is de omschrijving, tegenwoordig in het Engels; de naam komt uit de Nederlandse versie. Oude regels hebben geen id: dan geldt de term.
"""
import json
import re
import unicodedata
from datetime import datetime, timezone
from functools import lru_cache

from .paths import ROOT, TERMS as ADDITIONS_PATH

LEXICON = ROOT / "data" / "lexicon.json"


@lru_cache(maxsize=1)
def base_list() -> list[dict]:
    """De oorspronkelijke lijst; los van de zoekmachine, zodat het venster meteen opent."""
    return json.loads(LEXICON.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def iast() -> dict[str, str]:
    """Term uit de lijst -> spelling met diakritische tekens. Door de machine gemaakt; de lijst zelf blijft zoals de onderzoeker ze schreef."""
    path = LEXICON.with_name("lexicon_iast.json")
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _key(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "", s)


def load_changes() -> dict[str, dict]:
    if not ADDITIONS_PATH.exists():
        return {}
    active: dict[str, dict] = {}
    with ADDITIONS_PATH.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            key = rec.setdefault("id", rec.get("term"))
            active.pop(key, None)
            if not rec.get("retracted"):
                active[key] = rec
    return active


def _write(rec: dict) -> None:
    ADDITIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with ADDITIONS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**rec, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")


def _description(glosses: list[str]) -> str:
    """Omschrijvingen samen, zonder wat al (soms in een andere volgorde) in een andere omschrijving staat."""
    keep, words = [], lambda g: set(re.findall(r"\w+", g.lower()))
    for g in sorted(glosses, key=lambda g: -len(words(g))):  # stabiel: bij gelijke lengte blijft de eerste staan
        if not any(words(g) <= words(k) for k in keep):
            keep.append(g)
    return "; ".join(g for g in glosses if g in keep)


def glossary(base: list[dict]) -> list[dict]:
    """Alle termen zoals ze nu gelden. status: list, changed, own of hidden."""
    changes, out = load_changes(), []
    for e in base:
        row = {"id": e["term"], "term": e["term"], "variants": e["variants"], "description": _description(e["glosses_en"]),
               "iast": iast().get(e["term"], ""),
               "status": "list", "checked": bool(e.get("attested"))}
        if c := changes.pop(e["term"], None):
            row |= {"status": "hidden"} if c.get("hidden") else {
                "iast": row["iast"] if c["term"] == e["term"] else "", "status": "changed", "term": c["term"], "variants": c["variants"], "description": c.get("nl", "")}
        out.append(row)
    out += [{"id": k, "term": c["term"], "variants": c["variants"], "description": c.get("nl", ""), "status": "own", "checked": True}
            for k, c in changes.items() if not c.get("hidden")]
    return sorted(out, key=lambda r: _key(r["term"]))


def save_term(base: list[dict], term: str, variants: list[str], description: str, term_id: str = "") -> None:
    """Toevoegen (zonder id) of aanpassen. ValueError met een leesbare boodschap als het niet kan."""
    term, description = (re.sub(r"\s+", " ", x).strip()[:n] for x, n in ((term, 80), (description, 400)))
    if not _key(term):
        raise ValueError("Please fill in a term.")
    rows = glossary(base)
    if term_id and not any(r["id"] == term_id for r in rows):
        raise ValueError("This term is no longer in the glossary.")
    for r in rows:
        if r["id"] != term_id and (_key(r["term"]) == _key(term) or r["id"] == term):
            raise ValueError(f"“{r['term']}” is already in the glossary" + (", among the deleted terms. You can put it back there."
                                                                          if r["status"] == "hidden" else ". You can edit it there."))
    clean = [re.sub(r"\s+", " ", v).strip().lower()[:80] for v in [term, *variants]]
    _write({"id": term_id or term, "term": term, "variants": list(dict.fromkeys(v for v in clean if v))[:30], "nl": description, "source": "onderzoeker"})


def delete_term(base: list[dict], term_id: str) -> None:
    _write({"id": term_id, "hidden": True} if any(e["term"] == term_id for e in base) else {"id": term_id, "term": term_id, "retracted": True})


def restore_term(term_id: str) -> None:
    """Een term uit de lijst weer zoals hij oorspronkelijk was."""
    _write({"id": term_id, "retracted": True})
