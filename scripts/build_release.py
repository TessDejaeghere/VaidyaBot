"""Bouw de kopieerbare programmamap voor de onderzoeker (Windows).

Stappen: embeddable Python downloaden en klaarzetten, dependencies erin
installeren, projectbestanden kopiëren, snelkoppeling-script genereren.

  python scripts/build_release.py [--dest dist/VaidyaBot]

De sleutel wordt bewust NIET meegenomen: de onderzoeker vult zijn eigen sleutel in de app in.
"""
import argparse
import os
import secrets
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSIONS = ROOT / "scripts" / "release_versions.txt"
PY_VERSION = "3.11.9"
EMBED_URL = f"https://www.python.org/ftp/python/{PY_VERSION}/python-{PY_VERSION}-embed-amd64.zip"
GET_PIP = "https://bootstrap.pypa.io/get-pip.py"

COPY_DIRS = ["app", "rag", "public", ".chainlit",
             "data/index_etexts", "data/corpus", "data/translations_en", "data/translations_split", "data/literature", "data/reference", "data/page_maps", "local_llm", "models/search", "data/compare", "data/corpus_etexts", "assets"]
# per map niet meenemen: paden van deze computer
SKIP = {"local_llm": ["config.json"]}
COPY_FILES = ["chainlit.md", "data/annotations/words.db", "data/lexicon.json", "data/lexicon_iast.json", "data/lexicon_nl.json",
              "Start_VaidyaBot.bat", "requirements.txt", "scripts/release_versions.txt", "vaidyabot_version.json"]
# Gegevens van de onderzoeker: horen nooit in een pakket, anders overschrijft een update zijn werk (zie rag/paths.py)
PERSONAL = ["data/history.db", "data/history.db-wal", "data/history.db-shm", "data/corrections", "data/feedback", "data/notes", "data/articles", "data/sharing",
            "data/lexicon_additions.jsonl", "data/exports", "data/backups", ".files"]

SHORTCUT_PS1 = r"""# Eenmalig uitvoeren op de doelmachine: maakt de bureaubladsnelkoppeling.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
if (-not (Test-Path "$root\python\python.exe")) { Write-Host "Eerst de hele map kopieren, dan pas installeren."; exit 1 }
$ws = New-Object -ComObject WScript.Shell
$lnk = $ws.CreateShortcut("$([Environment]::GetFolderPath('Desktop'))\VaidyaBot.lnk")
$lnk.TargetPath = "$root\Start_VaidyaBot.bat"
$lnk.WorkingDirectory = $root
$lnk.WindowStyle = 7  # zwart venster geminimaliseerd; het startscherm toont de voortgang
$lnk.IconLocation = "$root\assets\app.ico"
$lnk.Description = "VaidyaBot"
$lnk.Save()
Write-Host "Snelkoppeling geplaatst op het bureaublad."
"""

INSTALL_BAT = """@echo off
rem Eenmalig dubbelklikken: zet VaidyaBot op het bureaublad.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0Maak_Snelkoppeling.ps1"
pause
"""

INSTALL_TXT = """VaidyaBot installeren (voor Tess)

1. Kopieer deze hele map naar de computer, bijvoorbeeld naar C:\\VaidyaBot (niet in OneDrive).
2. Dubbelklik op Installeer.bat. Op het bureaublad komt een snelkoppeling "VaidyaBot".
3. Start VaidyaBot met die snelkoppeling. De eerste keer duurt het langer.
4. VaidyaBot vraagt zelf om de OpenRouter-sleutel. Later wijzigen kan met "OpenRouter key" in het menu links.

Stond er al een oudere versie? Neem de gesprekken en verbeteringen over voordat je de nieuwe versie voor het eerst start.
Open een opdrachtprompt in deze map en typ (met het pad van de oude map):
   set "VAIDYABOT_USER_DATA=%USERPROFILE%\\VaidyaBot data"
   python\\python.exe -m rag.paths "C:\\pad\\naar\\de\\oude\\map"

Bijwerken: sluit VaidyaBot, vervang deze map door de nieuwe en doe stap 2 opnieuw.
Gesprekken, verbeteringen en eigen termen staan apart in "VaidyaBot data" en blijven bewaard.
"""


def run(cmd: list[str]) -> None:
    print("  $", " ".join(str(c) for c in cmd[:6]), "…", flush=True)
    # PYTHONNOUSERSITE voorkomt dat pip de user-site van een andere python ziet
    subprocess.run(cmd, check=True, env={**os.environ, "PYTHONNOUSERSITE": "1"})


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", default=str(ROOT / "dist" / "VaidyaBot"))
    args = ap.parse_args()
    dest = Path(args.dest)
    dest.mkdir(parents=True, exist_ok=True)
    pydir = dest / "python"

    # 1. embeddable python
    if not (pydir / "python.exe").exists():
        zip_path = dest / "python-embed.zip"
        print(f"download {EMBED_URL}")
        urllib.request.urlretrieve(EMBED_URL, zip_path)
        shutil.unpack_archive(zip_path, pydir, "zip")
        zip_path.unlink()
        # site-packages activeren in de embeddable distributie
        pth = next(pydir.glob("python*._pth"))
        pth.write_text(pth.read_text().replace("#import site", "import site"), encoding="utf-8")
        print("embeddable python klaargezet")

    # 2. pip + dependencies
    if not (pydir / "Scripts" / "pip.exe").exists():
        gp = dest / "get-pip.py"
        urllib.request.urlretrieve(GET_PIP, gp)
        run([str(pydir / "python.exe"), str(gp), "--no-warn-script-location"])
        gp.unlink()
    done, wanted = pydir / "geinstalleerd.txt", (ROOT / "requirements.txt").read_text() + VERSIONS.read_text()
    if not done.exists() or done.read_text() != wanted:  # opnieuw bouwen hoeft niet alles opnieuw te downloaden
        run([str(pydir / "python.exe"), "-m", "pip", "install", "--no-warn-script-location",
         "--ignore-installed", "--prefer-binary",
         "-r", str(ROOT / "requirements.txt")])
        done.write_text(wanted)

    # 3. projectbestanden
    for d in COPY_DIRS:
        src, tgt = ROOT / d, dest / d
        if not src.exists():
            print(f"  ontbreekt (overgeslagen): {d}")
            continue
        if tgt.exists():
            shutil.rmtree(tgt)
        # config.json van local_llm verwijst naar paden op deze computer
        shutil.copytree(src, tgt, ignore=shutil.ignore_patterns(*SKIP.get(d, ["__pycache__"])))
        print(f"  gekopieerd: {d}")
    for f in COPY_FILES:
        (dest / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / f, dest / f)
    shutil.copy2(ROOT / "docs" / "User_Guide_VaidyaBot_EN.pdf", dest / "VaidyaBot User Guide.pdf")
    if found := [p for p in PERSONAL if (dest / p).exists()]:
        sys.exit(f"STOP: persoonlijke gegevens in het pakket: {', '.join(found)}. "
                 "Bouw in een nieuwe map (--dest) of haal ze eerst weg.")

    # 4. snelkoppeling-script (de sleutel vult de onderzoeker in de app in)
    (dest / "Maak_Snelkoppeling.ps1").write_text(SHORTCUT_PS1, encoding="utf-8")
    (dest / "Installeer.bat").write_text(INSTALL_BAT, encoding="ascii", newline="\r\n")
    (dest / "INSTALLEREN.txt").write_text(INSTALL_TXT, encoding="utf-8-sig", newline="\r\n")
    if (dest / "openrouter_key.txt").exists():
        sys.exit("STOP: er staat een sleutel in het pakket")
    # eigen auth-secret per installatie (vereist voor de gespreksgeschiedenis)
    env_file = dest / ".env"
    if not env_file.exists():
        env_file.write_text(f"CHAINLIT_AUTH_SECRET={secrets.token_urlsafe(48)}\n",
                            encoding="utf-8")

    size = sum(f.stat().st_size for f in dest.rglob("*") if f.is_file()) / 1e9
    print(f"\nrelease klaar: {dest}  ({size:.1f} GB)")
    print("installatie op de doelmachine: zie INSTALLEREN.txt in die map")


if __name__ == "__main__":
    main()
