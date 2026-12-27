"""Zet het programma (geen teksten, index, modellen, sleutels of gegevens van de onderzoeker) in de aparte repo VaidyaBot.

  python scripts/export_repo.py                                   # alleen kopiëren naar C:/Users/<jij>/VaidyaBot
  python scripts/export_repo.py --release "What is new, in English"   # ook een nieuw versienummer: de app van de onderzoeker biedt het dan aan

Daarna in die map: git add -A, git commit, git push. Pas na de push ziet de onderzoeker de update.
Bestanden die alleen in de repo staan (README.md, .gitignore) blijven ongemoeid.
"""
import argparse
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from rag.update import UPDATABLE, VERSION_FILE, local_version  # noqa: E402

EXTRA = ("Start_VaidyaBot.bat", "scripts/build_release.py", "scripts/export_repo.py")
SKIP = ("public/editions/",)  # pdf's van SARIT: zitten in het installatiepakket
SECRET = re.compile(rb"sk-or-v1-[A-Za-z0-9]{8}|sk-(?:proj-)?[A-Za-z0-9_\-]{30}|hf_[A-Za-z0-9]{20}|gh[pousr]_[A-Za-z0-9]{20}|github_pat_[A-Za-z0-9_]{20}|BEGIN [A-Z ]*PRIVATE KEY")
OK_TYPES = {".py", ".jsx", ".css", ".js", ".json", ".toml", ".md", ".txt", ".bat", ".ps1", ".png", ".ico", ".svg"}


def files() -> list[str]:
    out = []
    for item in UPDATABLE + EXTRA:
        found = [p for p in (ROOT / item).rglob("*") if p.is_file()] if item.endswith("/") else [ROOT / item]
        out += [p.relative_to(ROOT).as_posix() for p in found if "__pycache__" not in p.parts]
    return sorted(f for f in out if not f.startswith(SKIP))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", default=str(ROOT.parent / "VaidyaBot"))
    ap.add_argument("--release", metavar="NOTES")
    a = ap.parse_args()
    target = Path(a.target)
    names = files()
    for f in names:
        if Path(f).suffix not in OK_TYPES:
            sys.exit(f"STOP: onverwacht bestand {f}")
        if SECRET.search((ROOT / f).read_bytes()):
            sys.exit(f"STOP: {f} lijkt een sleutel te bevatten")
    if a.release:
        today, old = f"{date.today():%Y.%m.%d}", local_version()
        n = 2 if old == today else int(old.rsplit(".", 1)[1]) + 1 if old.startswith(today + ".") else 0
        version = f"{today}.{n}" if n else today
        VERSION_FILE.write_text(json.dumps({"version": version, "notes": a.release}, ensure_ascii=False) + "\n", encoding="utf-8")
    for f in names:
        (target / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, target / f)
    gone = [p.relative_to(target).as_posix() for d in ("app", "rag", "public", "assets") for p in (target / d).rglob("*")
            if p.is_file() and p.relative_to(target).as_posix() not in names]
    print(f"{len(names)} bestanden naar {target}, versie {local_version()}")
    if gone:
        print("staan wel in de repo maar niet meer hier:", ", ".join(gone))


if __name__ == "__main__":
    main()
