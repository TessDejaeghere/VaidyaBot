"""Verzen die in de eTexts beginnen met de laatste halve regel van het vorige vers: "(slot van 20) |21| (vers 21) ||21||".

split_verse() herkent ze aan dat teken. De vertaling is apart gesplitst (scripts/split_halves.py) en geldt alleen zolang de
vertaling zelf niet gewijzigd is: na een correctie van de onderzoeker telt zijn tekst.

Een deel van de verzen is later in zijn geheel vertaald, met het slot erbij (jobs/heel). Dan staat die vertaling bij het vers zelf en is
"a" van het volgende vers leeg.
"""
import hashlib
import json
import re
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "data" / "translations_split" / "halves.jsonl"
MARK = re.compile(r"(.{12,}?\S)\s*\|?\s*\|\s*(\d+)\s*\|\s*(?!\|)\|?\s*(\S.{12,})", flags=re.S)


def split_verse(r: dict) -> tuple[str, str] | None:
    """(slot van het vorige vers, het vers zelf), of None."""
    # in proza staat het nummer ook tussen de alinea's van een en dezelfde passage: daar zegt het teken niets
    m = None if r["is_commentary"] or not r["poem"] else MARK.match(r["text_iast"])
    if not m or m[2] != re.sub(r"~\d+$", "", str(r["passage"])):
        return None
    return m[1], m[3].lstrip("| ")


def fingerprint(text: str) -> str:
    return hashlib.sha1(text.strip().encode("utf-8")).hexdigest()[:12]


@lru_cache(maxsize=1)
def _load() -> dict[str, dict]:
    if not FILE.exists():
        return {}
    return {r["id"]: r for r in map(json.loads, FILE.read_text(encoding="utf-8").splitlines())}


def split_translation(r: dict) -> tuple[str, str] | None:
    """(vertaling van het slot, vertaling van het vers), of None als ze niet gesplitst of intussen gecorrigeerd is."""
    s = _load().get(r["id"])
    return (s["a"], s["b"]) if s and r.get("en") and s["source"] == fingerprint(r["en"]) else None
