"""Glossarium-uitbreidingen van de onderzoeker: niet-destructieve overlay op data/lexicon.json."""
import json
from datetime import datetime, timezone

from .paths import TERMS as ADDITIONS_PATH


def load_additions() -> list[dict]:
    """Actieve toevoegingen; een latere regel met 'retracted' trekt een term in."""
    if not ADDITIONS_PATH.exists():
        return []
    active: dict[str, dict] = {}
    with ADDITIONS_PATH.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            if rec.get("retracted"):
                active.pop(rec["term"], None)
            else:
                active[rec["term"]] = rec
    return list(active.values())


def save_addition(term: str, variants: list[str], nl: str) -> dict:
    variants = list(dict.fromkeys([term.lower()] + [v.lower() for v in variants]))
    rec = {"term": term, "variants": variants, "nl": nl.strip(),
           "source": "onderzoeker",
           "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    ADDITIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with ADDITIONS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def retract_addition(term: str) -> None:
    """Niet-destructief intrekken: het logbestand houdt de hele historie."""
    with ADDITIONS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"term": term, "retracted": True,
                            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds")},
                           ensure_ascii=False) + "\n")
