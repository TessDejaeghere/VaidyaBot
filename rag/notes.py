"""Notities van de onderzoeker: een gemiste passage, of een inhoudelijke bijsturing van een antwoord.

Ze gaan niet allemaal mee met elke vraag. Per vraag zoeken we op betekenis hoogstens POOL notities die in de buurt komen; een snel model
kiest daaruit welke echt van toepassing zijn (gelijkenis alleen was te grof: zie scripts/eval_notes.py). Alleen die gaan mee:
- "passage": deze verzen horen bij vragen als deze; ze komen dan altijd mee als bron
- "remark":  een korte aanwijzing over een onderwerp; het model leest ze alleen bij een vraag over dat onderwerp
- "rule":    een algemene regel; gaat altijd mee, dus hoogstens MAX_RULES

Het bestand groeit alleen aan: wijzigen en wissen zijn nieuwe regels met hetzelfde id, dus niets gaat verloren.
"""
import json
import re
import uuid
from datetime import datetime, timezone

import numpy as np

from .openrouter import chat
from .paths import NOTES

KINDS = ("passage", "remark", "rule")
MAX_RULES, MAX_REMARKS, MAX_PASSAGES, MAX_CHARS = 10, 4, 4, 600
POOL, NEAR = 12, 0.20  # online: ruime voorselectie
CHOOSER = "anthropic/claude-haiku-5.5"
CHOOSE = """A researcher keeps notes on ancient Indian medical texts. Decide which notes apply to a NEW QUESTION.

- A PASSAGE note says: these verses belong with an earlier question. It applies if the new question asks about the same matter, also in other \
words, from another angle that the same verses would answer, or as a part or a whole of it. It does not apply if the new question only shares a \
broad field, such as pregnancy or menstruation.
- A REMARK note is an instruction or fact about a subject. It applies if an answer to the new question would deal with that subject.

Reply with only the numbers of the notes that apply, separated by commas, or NONE."""
# zonder internet of als het kiezen mislukt: alleen bij sterke gelijkenis tussen de vraag en de notitie; e5 geeft over de hele lijn hogere getallen (zie FEEDBACK_SIM in search.py)
SIM = {"openai": {"passage": 0.60, "remark": 0.50}, "local": {"passage": 0.90, "remark": 0.88}}


def load(deleted: bool = False) -> list[dict]:
    if not NOTES.exists():
        return []
    out: dict[str, dict] = {}
    for line in NOTES.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["note_id"]] = {**out.get(r["note_id"], {}), **r}
    return [r for r in out.values() if deleted or not r.get("deleted")]


def _write(rec: dict) -> dict:
    NOTES.parent.mkdir(parents=True, exist_ok=True)
    with NOTES.open("a", encoding="utf-8") as f:
        f.write(json.dumps({**rec, "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
    return rec


def add(kind: str, question: str, text: str = "", passages: list[str] | None = None, by: str = "") -> dict:
    text = re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]
    if kind not in KINDS or (kind == "passage") != bool(passages) or kind != "passage" and not text:
        raise ValueError("incomplete note")
    if kind == "rule" and sum(n["kind"] == "rule" for n in load()) >= MAX_RULES:
        raise ValueError(f"There are already {MAX_RULES} general rules. Delete or combine one first.")
    return _write({"note_id": uuid.uuid4().hex[:10], "kind": kind, "question": question.strip(), "text": text,
                   "passages": passages or [], "by": by, "corpus": "etexts"})


def edit(note_id: str, text: str) -> None:
    text = re.sub(r"\s+", " ", text).strip()[:MAX_CHARS]
    if text and any(n["note_id"] == note_id and n["kind"] != "passage" for n in load()):
        _write({"note_id": note_id, "text": text})


def delete(note_id: str) -> None:
    if any(n["note_id"] == note_id for n in load()):
        _write({"note_id": note_id, "deleted": True})


def _choose(question: str, near: list[dict]) -> list[dict] | None:
    """De notities die van toepassing zijn; None als het niet lukt."""
    if not near:
        return []
    listing = "\n".join(f"{i}. PASSAGE note, with the question: {n['question'][:300]}" if n["kind"] == "passage" else
                        f"{i}. REMARK note: {n['text']} (written with the question: {n['question'][:200]})" for i, n in enumerate(near, 1))
    try:
        text, _ = chat([{"role": "system", "content": CHOOSE}, {"role": "user", "content": f"NEW QUESTION: {question}\n\nNOTES:\n{listing}"}],
                       model=CHOOSER, max_tokens=1500)
        picked = dict.fromkeys(int(x) for x in re.findall(r"\d+", text))
    except Exception:  # noqa: BLE001: dan beslist de gelijkenis
        return None
    return [near[i - 1] for i in picked if 1 <= i <= len(near)]


def matching(question: str, searcher, backend: str | None = None) -> dict[str, list[dict]]:
    """{"passage": [...], "remark": [...], "rule": [...]}: alleen wat bij deze vraag past, het best passende eerst."""
    backend = backend or searcher.backend
    notes = load()
    out = {k: [] for k in KINDS}
    out["rule"] = [n for n in notes if n["kind"] == "rule"][:MAX_RULES]
    others = [n for n in notes if n["kind"] != "rule"]
    if not others:
        return out
    # een aanwijzing past bij de vraag waar ze over ging, of bij vragen over wat er in de aanwijzing zelf staat
    keys = {n["note_id"]: [t for t in (n["question"], n["text"] if n["kind"] == "remark" else "") if t] for n in others}
    vecs = searcher.cached_vecs([t for ts in keys.values() for t in ts], backend)
    qv = searcher.query_vec(question, backend)
    for n in others:
        n["sim"] = max((float(np.asarray(vecs[t], dtype=np.float32) @ qv) for t in keys[n["note_id"]]), default=0.0)
    if backend == "openai":
        near = sorted((n for n in others if n["sim"] >= NEAR), key=lambda n: -n["sim"])[:POOL]
        if (chosen := _choose(question, near)) is not None:
            for kind, limit in (("passage", MAX_PASSAGES), ("remark", MAX_REMARKS)):
                out[kind] = [n for n in chosen if n["kind"] == kind][:limit]
            return out
    for kind, limit in (("passage", MAX_PASSAGES), ("remark", MAX_REMARKS)):
        good = [n for n in others if n["kind"] == kind and n["sim"] >= SIM.get(backend, SIM["openai"])[kind]]
        out[kind] = sorted(good, key=lambda n: -n["sim"])[:limit]
    return out


def as_prompt(found: dict[str, list[dict]]) -> str:
    """Wat het model leest; leeg als er niets past."""
    lines = [f"- (always) {n['text']}" for n in found["rule"]] + [
        f"- (written with the question \"{n['question'][:200]}\") {n['text']}" for n in found["remark"]]
    return ("THE RESEARCHER'S OWN NOTES. The researcher is the expert: follow a note where it applies to this question and ignore it where it "
            "does not. A note is not a source: never cite it, and never present its content as something the texts say. If a passage "
            "contradicts a note, say so.\n" + "\n".join(lines) + "\n\n") if lines else ""


def lookup(searcher, work: str, section: int, chapter: int, verse: int) -> list[dict]:
    """De grondtekst bij een verwijzing; lange passages staan in stukken."""
    rows = searcher.con.execute("SELECT rowid FROM chunks WHERE work=? AND section_n=? AND chapter_n=? AND is_commentary=0 AND first<=? AND last>=? "
                                "ORDER BY rowid LIMIT 6", (work, section, chapter, verse, verse)).fetchall()
    return [searcher._record(r[0]) for r in rows]


def sections(searcher, works: list[str]) -> list[dict]:
    rows = searcher.con.execute("SELECT work, section_n, section, max(chapter_n) FROM chunks WHERE is_commentary=0 GROUP BY 1, 2 ORDER BY 1, 2").fetchall()
    return [{"work": w, "n": n, "name": s, "chapters": c} for w in works for w2, n, s, c in rows if w2 == w]
