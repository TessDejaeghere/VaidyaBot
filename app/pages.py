"""De pagina's uit het menu links: glossarium, notities, artikelen, tekstvergelijking en sleutel.

public/nav.js zet het menu in de zijbalk en legt een pagina als apart venster (iframe) óver het gesprek. Het gesprek zelf blijft dus gewoon
openstaan, ook terwijl er een antwoord geschreven wordt. public/pages/pages.js tekent de pagina's met de gegevens van hieronder.
"""
import asyncio
import tempfile
from pathlib import Path

from chainlit.auth import get_current_user
from chainlit.logger import logger
from fastapi import APIRouter, Body, Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse, HTMLResponse

from rag import articles, compare, lexicon_extra, literature, notes, openrouter
from rag.answer import citation

VERSION = 1  # ophogen na een wijziging in public/pages, anders toont de browser de oude
SHELL = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>VaidyaBot</title><meta name="viewport" content="width=device-width">
<link rel="stylesheet" href="/public/pages/pages.css?v={VERSION}"></head>
<body><main id="page"></main><script src="/public/pages/pages.js?v={VERSION}"></script></body></html>"""


def register(web, get_searcher, demo: bool) -> None:
    api = APIRouter(prefix="/vb")
    login = [Depends(get_current_user)]  # zelfde aanmelding als het gesprek

    def not_in_demo() -> None:
        if demo:  # de online demo bewaart geen artikelen van anderen en heeft één vaste sleutel
            raise HTTPException(404)

    def by(user) -> str:
        return user.identifier if user else "onderzoeker"

    @api.get("/page")
    async def page() -> HTMLResponse:
        return HTMLResponse(SHELL, headers={"Cache-Control": "no-cache"})

    @api.get("/menu", dependencies=login)
    def menu() -> list[str]:
        return ["glossary", "notes"] + ([] if demo else ["articles"]) + (["compare"] if compare.available() else []) + ([] if demo else ["key"])

    # -- glossarium --
    def refresh_terms() -> None:
        try:
            get_searcher().refresh_lexicon()
        except Exception:  # noqa: BLE001: de wijziging is al bewaard en geldt anders na een herstart
            logger.exception("glossary refresh failed")

    @api.get("/glossary", dependencies=login)
    def glossary() -> dict:
        return {"rows": lexicon_extra.glossary(lexicon_extra.base_list())}

    @api.post("/glossary", dependencies=login)
    async def glossary_change(p: dict = Body()) -> dict:
        base = lexicon_extra.base_list()
        try:
            if p["do"] == "save":
                lexicon_extra.save_term(base, p["term"], p["variants"], p["description"], p.get("id") or "")
            elif p["do"] == "delete":
                lexicon_extra.delete_term(base, p["id"])
            elif p["do"] == "restore":
                lexicon_extra.restore_term(p["id"])
        except ValueError as e:
            return {"error": str(e)}
        asyncio.get_running_loop().run_in_executor(None, refresh_terms)  # de zoekmachine kan nog aan het laden zijn: niet op wachten
        return {"rows": lexicon_extra.glossary(base)}

    # -- notities --
    def note_rows() -> list[dict]:
        rows = notes.load()
        s = get_searcher() if any(n["passages"] for n in rows) else None
        return [{**{k: n[k] for k in ("note_id", "kind", "question", "text")},
                 "refs": "; ".join(citation(r) for i in n["passages"] if (r := s.by_id(i)))} for n in rows]

    @api.get("/notes", dependencies=login)
    def note_list() -> dict:
        return {"rows": note_rows()}

    @api.post("/notes", dependencies=login)
    def note_change(p: dict = Body()) -> dict:
        if p["do"] == "edit":
            notes.edit(p["id"], p["text"])
        elif p["do"] == "delete":
            notes.delete(p["id"])
        return {"rows": note_rows()}

    # -- eigen artikelen --
    @api.get("/articles", dependencies=[*login, Depends(not_in_demo)])
    def article_list() -> dict:
        return {"rows": articles.load(), "hasKey": openrouter.has_key(), "maxMb": articles.MAX_MB}

    @api.post("/articles", dependencies=[*login, Depends(not_in_demo)])
    def article_change(p: dict = Body()) -> dict:
        if p["do"] == "edit":
            articles.edit(p["id"], p)
        elif p["do"] == "delete":
            articles.delete(p["id"])
        return {"rows": articles.load()}

    @api.post("/articles/file", dependencies=[*login, Depends(not_in_demo)])
    def article_add(file: UploadFile) -> dict:
        name = Path(file.filename or "article.pdf").name
        if not name.lower().endswith(".pdf"):
            return {"error": "this is not a PDF."}
        if (file.size or 0) > articles.MAX_MB * 1024 * 1024:
            return {"error": f"this file is larger than {articles.MAX_MB} MB."}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "upload.pdf"
            path.write_bytes(file.file.read())
            try:
                a = articles.add(path, name)
            except articles.ArticleError as e:
                return {"error": str(e)}
            except Exception:  # noqa: BLE001
                logger.exception("article failed")
                return {"error": "this did not work. Check your internet connection and your OpenRouter credit, and try again."}
        return {"added": f"{a['author'] or 'author unknown'}{', ' + a['year'] if a['year'] else ''}, {a['title']}", "rows": articles.load()}

    @api.get("/articles/{art_id}/pdf", dependencies=[*login, Depends(not_in_demo)])
    def article_pdf(art_id: str) -> FileResponse:
        if not (path := articles.pdf(art_id)):
            raise HTTPException(404)
        return FileResponse(path, media_type="application/pdf", content_disposition_type="inline")

    @api.get("/literature", dependencies=login)
    def literature_list(q: str = "", start: int = 0) -> dict:
        return literature.browse(q[:200], max(start, 0))

    # -- tekstversies vergelijken --
    @api.get("/compare/toc", dependencies=login)
    def compare_toc() -> dict:
        return compare.toc()

    @api.get("/compare/chapter", dependencies=login)
    def compare_chapter(work: str, section: int, chapter: int) -> dict:
        found = compare.toc().get(work, {}).get("sections", [])
        if not any(s == section and chapter in chapters for s, _, chapters in found):
            raise HTTPException(404)
        return compare.chapter(work, section, chapter)

    @api.get("/compare/verse", dependencies=login)
    def compare_verse(id: str) -> dict:  # noqa: A002
        if not (data := compare.verse(id)):
            raise HTTPException(404)
        return data

    @api.post("/compare/choice")
    def compare_choice(p: dict = Body(), user=Depends(get_current_user)) -> dict:
        try:
            compare.save_choice(p["id"], p.get("choice") or "", p.get("note") or "", by=by(user))
        except ValueError as e:
            return {"error": str(e)}
        return {"ok": True}

    # -- OpenRouter-sleutel: gaat alleen naar binnen, nooit terug naar de browser --
    @api.get("/key", dependencies=[*login, Depends(not_in_demo)])
    def key_status() -> dict:
        return {"hasKey": openrouter.has_key()}

    @api.post("/key", dependencies=[*login, Depends(not_in_demo)])
    def key_save(p: dict = Body()) -> dict:
        return {"result": openrouter.save_key(str(p.get("key", ""))), "hasKey": openrouter.has_key()}

    before = len(web.router.routes)
    web.include_router(api)
    routes = web.router.routes  # vóór de vangnetroute van Chainlit, die anders alles opvangt
    routes[:] = routes[before:] + routes[:before]
