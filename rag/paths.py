"""Waar de gegevens van de onderzoeker staan: los van het programma, zodat een update ze nooit overschrijft.

In de geïnstalleerde versie zet Start_VaidyaBot.bat VAIDYABOT_USER_DATA op "VaidyaBot data" in de
persoonlijke map van de gebruiker. Zonder die variabele (ontwikkelmap, demo) is het gewoon data/.

  python -m rag.paths "C:\\oude\\VaidyaBot-map"     gegevens uit een oudere installatie overnemen
"""
import os
import shutil
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
USER_DATA = Path(os.environ.get("VAIDYABOT_USER_DATA", "").strip().strip('"') or ROOT / "data")

HISTORY_DB = USER_DATA / "history.db"
CORRECTIONS = USER_DATA / "corrections" / "corrections.jsonl"
FEEDBACK = USER_DATA / "feedback" / "feedback.jsonl"
NOTES = USER_DATA / "notes" / "notes.jsonl"
ARTICLES = USER_DATA / "articles"  # met de pdf's; te groot voor de dagelijkse kopie
TERMS = USER_DATA / "lexicon_additions.jsonl"
EXPORTS = USER_DATA / "exports"
BACKUPS = USER_DATA / "backups"
USER_FILES = (HISTORY_DB, CORRECTIONS, FEEDBACK, NOTES, TERMS)
KEEP_BACKUPS = 14


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    if src.suffix == ".db":  # ook juist als de app de database net gebruikt
        with sqlite3.connect(src) as a, sqlite3.connect(tmp) as b:
            a.backup(b)
        a.close()
        b.close()
    else:
        shutil.copy2(src, tmp)
    os.replace(tmp, dst)


def adopt(old_data: Path) -> list[str]:
    """Bestanden uit een oudere data-map overnemen; wat er al staat blijft altijd staan."""
    if old_data.resolve() == USER_DATA.resolve():
        return []
    done = []
    for f in USER_FILES:
        rel = f.relative_to(USER_DATA)
        if (old_data / rel).is_file() and not f.exists():
            _copy(old_data / rel, f)
            done.append(rel.as_posix())
    return done


def backup() -> Path | None:
    """Eén reservekopie per dag van alles wat de onderzoeker zelf gemaakt heeft; de laatste 14 dagen blijven."""
    day = BACKUPS / date.today().isoformat()
    files = [f for f in USER_FILES if f.exists()]
    if not files or day.exists():
        return None
    for f in files:
        _copy(f, day / f.relative_to(USER_DATA))
    for old in sorted(d for d in BACKUPS.iterdir() if d.is_dir() and len(d.name) == 10)[:-KEEP_BACKUPS]:
        shutil.rmtree(old)
    return day


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    source = Path(sys.argv[1])
    source = source / "data" if (source / "data").is_dir() else source
    print(f"naar {USER_DATA}:", ", ".join(adopt(source)) or "niets over te nemen (bestaat al, of niets gevonden)")
