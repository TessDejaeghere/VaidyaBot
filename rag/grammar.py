"""Woordontleding bij een vers: vorm in de tekst, grondvorm en grammatica, vooraf gemaakt met het ByT5-model van Dharmamitra.

Staat in data/annotations/words.db (scripts/build_words_db.py). Het blijft machinewerk en geldt alleen voor de tekst waarvoor het
gemaakt is: na een correctie van het Sanskriet tonen we het niet meer.
"""
import json
import re
import sqlite3
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "annotations" / "words.db"
NUMBER = {"S": "singular", "Du": "dual", "P": "plural"}
CASE = {"N": "nominative", "A": "accusative", "I": "instrumental", "D": "dative", "B": "ablative", "G": "genitive", "L": "locative", "V": "vocative"}
GENDER = {"M": "masculine", "F": "feminine", "Ne": "neuter"}
TENSE = {"Pr": "present", "Ps": "past", "Fu": "future"}
MOOD = {"In": "", "O": "optative", "Im": "imperative", "ImIn": "imperfect", "Su": "subjunctive", "Pe": "", "": ""}
NOMINAL = re.compile(r"(S|Du|P)([NAIDBGLV])(?:(Pa)(Pr|Ps|Fu)?)?(M|F|Ne)?(Pv)?(Gd)?$")
VERB = re.compile(r"(S|Du|P)(Pr|Ps|Fu)?([123])(ImIn|In|O|Im|Su)?(Pv)?(?:Th|Fs|Fis|Pe)?$")
STEM = re.compile(r"(?:(Pa)(Pr|Ps|Fu)?(Pv)?|(Gd)|(Co)|(In))?(Cp|U)?$")


def explain(tag: str) -> str:
    """"SGPaPrF" -> "genitive singular feminine, present participle"; leeg bij een onverbuigbaar woord of een onbekend teken."""
    tag = tag.rstrip("?")
    if m := NOMINAL.match(tag):
        number, case, pa, tense, gender, passive, gd = m.groups()
        out = " ".join(x for x in (CASE[case], NUMBER[number], GENDER.get(gender or "", "")) if x)
        if pa:
            out += ", " + " ".join(x for x in (TENSE.get(tense or "Ps", ""), "passive" if passive else "", "participle") if x)
        return out + (", gerundive" if gd else "")
    if m := VERB.match(tag):
        number, tense, person, mood, passive = m.groups()
        kind = MOOD[mood or ""] or TENSE.get(tense or "", "")
        return " ".join(x for x in ({"1": "1st", "2": "2nd", "3": "3rd"}[person] + " person", NUMBER[number], kind, "passive" if passive else "") if x)
    if tag and (m := STEM.match(tag)):
        pa, tense, passive, gd, co, inf, form = m.groups()
        word = (" ".join(x for x in (TENSE.get(tense or "Ps", ""), "passive" if passive else "", "participle") if x) if pa
                else "gerundive" if gd else "absolutive" if co else "infinitive" if inf else "")
        return ", ".join(x for x in (word, "in compound" if form == "Cp" else "") if x)
    return ""


def words(slm: str) -> list[dict]:
    """[{"form", "lemma", "grammar"}]; form is leeg als het model alleen de grondvorm gaf."""
    out = []
    for token in slm.split():
        bits = token.rsplit("_", 2)
        if len(bits) == 3 and re.search(r"[^\W\d_]", bits[1]):
            out.append({"form": bits[0].strip("_"), "lemma": bits[1], "grammar": explain(bits[2])})
    return out


def analysis(chunk_id: str, text: str) -> list[dict]:
    """Per halve regel {"line", "words"}; leeg als er geen ontleding is of de tekst intussen veranderd is."""
    if not DB.exists():
        return []
    con = sqlite3.connect(DB)
    try:
        row = con.execute("SELECT text_hash, parts FROM words WHERE id=?", (chunk_id,)).fetchone()
    finally:
        con.close()
    from .halves import fingerprint
    if not row or row[0] != fingerprint(text):
        return []
    return [{"line": line, "words": w} for line, slm in json.loads(row[1]) if (w := words(slm))]
