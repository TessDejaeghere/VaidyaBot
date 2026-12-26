"""Correctielaag met versiegeschiedenis: machine eerst, elke ingreep van de onderzoeker erbovenop.

Zelfde principe als in Navapp: de machineversie wordt nooit overschreven, elke latere lezing blijft
bewaard met datum, naam en status, en de laatste geldt.

data/corrections/corrections.jsonl, alleen aanvullen, één JSON per regel:
  id, field ("nl" | "en" | "text_iast" | "melding"), new, note, ts   (sinds v1)
  by       wie
  status   "verbeterd" | "goedgekeurd" | "teruggezet" | "gekozen"
  old      wat er op dat moment stond
  machine  {"model", "ts", "sha"} van de machineversie die beoordeeld werd (alleen vertalingen)
  texts    {"etexts", "sarit"}: de twee teksten bij een keuze tussen versies (veld "editie", zie compare.py)
  corpus   "etexts": het id hoort bij de eTexts (sinds 26-12-2026)
Regels van vóór v2 missen deze velden en blijven geldig. Verbeteringen zonder corpus horen bij de oude SARIT-tekst en
zijn Nederlandse vertaling: ze blijven in het logboek, maar worden niet op de eTexts toegepast (de nummers verschillen).
"""
import json
from datetime import datetime

from .paths import CORRECTIONS as CORR_FILE

FIELDS = ("nl", "en", "text_iast", "melding")  # wat de onderzoeker in de app kan verbeteren
LABELS = {"nl": "Dutch translation", "en": "translation", "text_iast": "Sanskrit", "melding": "reference (reported)",
          "editie": "choice between text versions"}
STATUSES = ("verbeterd", "goedgekeurd", "teruggezet", "gekozen")


def read_log() -> list[dict]:
    if not CORR_FILE.exists():
        return []
    with CORR_FILE.open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_corrections() -> dict[str, dict[str, dict]]:
    """{chunk_id: {field: laatste ingreep}}; na "teruggezet" geldt weer de machineversie."""
    out: dict[str, dict[str, dict]] = {}
    for r in read_log():
        if r.get("corpus") != "etexts":
            continue
        if r.get("status") == "teruggezet":
            out.get(r["id"], {}).pop(r["field"], None)
            continue
        out.setdefault(r["id"], {})[r["field"]] = {
            "new": r["new"], "note": r.get("note", ""), "ts": r["ts"],
            "by": r.get("by", ""), "status": r.get("status", "verbeterd")}
    return {k: v for k, v in out.items() if v}


def save_correction(chunk_id: str, field: str, new_text: str, note: str = "", *, by: str = "onderzoeker",
                    old: str | None = None, status: str = "verbeterd", machine: dict | None = None, texts: dict | None = None) -> dict:
    if status not in STATUSES:
        raise ValueError(f"onbekende status: {status}")
    CORR_FILE.parent.mkdir(parents=True, exist_ok=True)
    rec = {"id": chunk_id, "field": field, "new": new_text.strip(), "note": note.strip(),
           "ts": datetime.now().isoformat(timespec="seconds"), "by": by, "status": status, "corpus": "etexts"}
    if old is not None:
        rec["old"] = old
    if machine:
        rec["machine"] = machine
    if texts:
        rec["texts"] = texts
    with CORR_FILE.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def history(chunk_id: str, field: str, machine_text: str | None, machine: dict | None = None,
            log: list[dict] | None = None) -> list[dict]:
    """Alle versies na elkaar: de machine, dan elke ingreep van een mens."""
    out = [{"source": "machine", "by": (machine or {}).get("model", ""), "ts": (machine or {}).get("ts", ""),
            "status": "machine", "text": machine_text, "note": ""}] if machine_text else []
    for r in log if log is not None else read_log():
        if r["id"] == chunk_id and r["field"] == field:
            out.append({"source": "mens", "by": r.get("by", ""), "ts": r["ts"], "status": r.get("status", "verbeterd"),
                        "text": machine_text if r.get("status") == "teruggezet" else r["new"], "note": r.get("note", "")})
    return out


def apply_to_record(rec: dict, corrections: dict[str, dict[str, dict]]) -> dict:
    """Overlay op een zoekresultaat. `origin` zegt per veld van wie de getoonde tekst is."""
    c = corrections.get(rec["id"], {})
    origin = {f: {"status": "machine"} for f in ("nl", "en") if rec.get(f)}
    corrected = []
    for f, v in c.items():
        rec[f] = v["new"]
        origin[f] = {k: v.get(k, d) for k, d in (("status", "verbeterd"), ("by", ""), ("ts", ""))}
        if origin[f]["status"] != "goedgekeurd":
            corrected.append("translation" if f == "nl" else LABELS.get(f, f))
    rec["origin"] = origin
    if corrected:
        rec["corrected_fields"] = corrected
    return rec
