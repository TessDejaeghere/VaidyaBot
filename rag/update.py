"""Updates ophalen van GitHub, zoals bij Navapp: kijken of er een nieuwere versie is, dat melden, en op verzoek installeren.

De repo bevat alleen het programma en vaidyabot_version.json ({"version": "2026.12.26", "notes": "..."}). Installeren haalt de repo op als
zip en zet alleen de bestanden uit UPDATABLE over deze installatie. Teksten, index, modellen, sleutel en alles van de onderzoeker blijven
staan. Vervangen bestanden blijven bewaard in _backup/<oude versie>/; gaat er iets mis, dan komt de oude versie meteen terug.
Alleen in een geïnstalleerde versie (met python\\ ernaast), nooit in de ontwikkelmap. Testen zonder GitHub: VAIDYABOT_UPDATE_SOURCE = map met
vaidyabot_version.json en main.zip.
"""
import io
import json
import os
import shutil
import ssl
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO, BRANCH = "TessDejaeghere/VaidyaBot", "main"
VERSION_FILE = ROOT / "vaidyabot_version.json"
REMOTE_VERSION = f"https://raw.githubusercontent.com/{REPO}/{BRANCH}/vaidyabot_version.json"
REMOTE_ZIP = f"https://codeload.github.com/{REPO}/zip/refs/heads/{BRANCH}"
# Start_VaidyaBot.bat hoort hier bewust niet bij: Windows leest dat bestand nog terwijl de app draait
UPDATABLE = ("app/", "rag/", "public/", "assets/", ".chainlit/", "chainlit.md", "requirements.txt", "scripts/release_versions.txt",
             "vaidyabot_version.json")


def supported() -> bool:
    return (ROOT / "python" / "python.exe").exists() and not (ROOT / ".git").exists()


def _get(url: str, timeout: int) -> bytes:
    if local := os.environ.get("VAIDYABOT_UPDATE_SOURCE"):
        return (Path(local) / ("main.zip" if url == REMOTE_ZIP else "vaidyabot_version.json")).read_bytes()
    req = urllib.request.Request(url, headers={"User-Agent": "VaidyaBot-updater", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout, context=ssl.create_default_context()) as r:
        return r.read()


def _key(version: str) -> tuple[int, ...]:
    return tuple(int(p) for p in version.split(".") if p.isdigit())


def local_version() -> str:
    try:
        return json.loads(VERSION_FILE.read_text(encoding="utf-8"))["version"]
    except (OSError, ValueError, KeyError):
        return "0"


def check() -> dict | None:
    """{"version", "notes"} van een nieuwere versie; None als er geen is, of als GitHub niet bereikbaar is."""
    try:
        remote = json.loads(_get(REMOTE_VERSION, 8))
        return remote if _key(remote["version"]) > _key(local_version()) else None
    except Exception:  # noqa: BLE001: zonder internet of bij een storing moet de app gewoon werken
        return None


def _packages() -> None:
    r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-warn-script-location",
                        "-r", str(ROOT / "requirements.txt")], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"pip: {r.stderr[-500:]}")


def install() -> dict:
    """Nieuwste versie over deze installatie zetten. Geeft {"from", "to", "files"}; bij een fout staat de oude versie er weer."""
    if not supported():
        raise RuntimeError("updates only work in an installed version")
    old = local_version()
    archive = zipfile.ZipFile(io.BytesIO(_get(REMOTE_ZIP, 180)))
    names = [n for n in archive.namelist() if not n.endswith("/")]
    prefix = names[0].split("/", 1)[0] + "/"  # GitHub zet alles in VaidyaBot-main/
    new = {n[len(prefix):]: archive.read(n) for n in names if n.startswith(prefix)}
    new = {rel: data for rel, data in new.items() if rel.startswith(UPDATABLE) and ".." not in Path(rel).parts}
    if not {"app/chainlit_app.py", "rag/update.py", "vaidyabot_version.json"} <= set(new):
        raise RuntimeError("the download does not look like VaidyaBot")
    for rel, data in new.items():
        if rel.endswith(".py"):
            compile(data, rel, "exec")  # een beschadigd bestand mag er nooit op komen
    todo = {rel: data for rel, data in new.items() if not (ROOT / rel).exists() or (ROOT / rel).read_bytes() != data}
    keep, had = ROOT / "_backup" / old, {rel for rel in todo if (ROOT / rel).exists()}
    for rel in had:
        (keep / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / rel, keep / rel)
    try:
        for rel in sorted(todo, key=lambda r: r == "vaidyabot_version.json"):  # het versienummer als laatste
            target = ROOT / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".new")
            tmp.write_bytes(todo[rel])
            os.replace(tmp, target)
        if {"requirements.txt", "scripts/release_versions.txt"} & set(todo):
            _packages()
    except Exception:
        for rel in todo:
            if rel in had:
                shutil.copy2(keep / rel, ROOT / rel)
            else:
                (ROOT / rel).unlink(missing_ok=True)
        raise
    return {"from": old, "to": local_version(), "files": len(todo)}
