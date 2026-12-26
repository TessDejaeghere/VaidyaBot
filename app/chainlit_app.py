"""Chainlit chat-UI. Start:  chainlit run app/chainlit_app.py -w"""
import asyncio
import hmac
import json
import os
import re
import sqlite3
import sys
import threading
from pathlib import Path

import chainlit as cl
import pandas as pd
from chainlit.config import config as chainlit_config
from chainlit.data.sql_alchemy import SQLAlchemyDataLayer
from chainlit.server import app as web

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag import articles, compare, literature, local_llm, notes, paths, update  # noqa: E402
from rag.grammar import analysis  # noqa: E402
from rag.halves import split_translation, split_verse  # noqa: E402
from rag.answer import LOCAL_MODEL, answer, citation, origin_note, export_rows, kind, translation  # noqa: E402
from rag.corrections import FIELDS, apply_to_record, save_correction  # noqa: E402
from rag.feedback import save_feedback  # noqa: E402
from rag.lexicon_extra import load_additions, retract_addition, save_addition  # noqa: E402
from rag import openrouter  # noqa: E402
from rag.report import build_report  # noqa: E402
from rag.search import Searcher  # noqa: E402
from rag.works import BRHATTRAYI, COMMENTATORS, WORKS, commentator_label, name_of, short_name  # noqa: E402

EXPORT_DIR, HISTORY_DB = paths.EXPORTS, paths.HISTORY_DB


class FreshFiles:
    """Na een update moet de browser de nieuwe panelen en vormgeving gebruiken, niet zijn bewaarde oude kopie."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        async def with_header(message):
            if message["type"] == "http.response.start":
                message["headers"] = [*message["headers"], (b"cache-control", b"no-cache")]
            await send(message)
        fresh = scope["type"] == "http" and scope["path"].startswith("/public/") and scope["path"].endswith((".jsx", ".css"))
        await self.app(scope, receive, with_header if fresh else send)


web.add_middleware(FreshFiles)

# Chainlit-datalaagschema (officieel), vertaald naar SQLite-typen.
HISTORY_SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    "id" TEXT PRIMARY KEY,
    "identifier" TEXT NOT NULL UNIQUE,
    "metadata" TEXT NOT NULL,
    "createdAt" TEXT
);
CREATE TABLE IF NOT EXISTS threads (
    "id" TEXT PRIMARY KEY,
    "createdAt" TEXT,
    "name" TEXT,
    "userId" TEXT,
    "userIdentifier" TEXT,
    "tags" TEXT,
    "metadata" TEXT,
    FOREIGN KEY ("userId") REFERENCES users("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS steps (
    "id" TEXT PRIMARY KEY,
    "name" TEXT NOT NULL,
    "type" TEXT NOT NULL,
    "threadId" TEXT NOT NULL,
    "parentId" TEXT,
    "streaming" INTEGER NOT NULL,
    "waitForAnswer" INTEGER,
    "isError" INTEGER,
    "metadata" TEXT,
    "tags" TEXT,
    "input" TEXT,
    "output" TEXT,
    "createdAt" TEXT,
    "command" TEXT,
    "start" TEXT,
    "end" TEXT,
    "generation" TEXT,
    "showInput" TEXT,
    "language" TEXT,
    "indent" INTEGER,
    "defaultOpen" INTEGER,
    "autoCollapse" INTEGER,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS elements (
    "id" TEXT PRIMARY KEY,
    "threadId" TEXT,
    "type" TEXT,
    "url" TEXT,
    "chainlitKey" TEXT,
    "name" TEXT NOT NULL,
    "display" TEXT,
    "objectKey" TEXT,
    "size" TEXT,
    "page" INTEGER,
    "language" TEXT,
    "forId" TEXT,
    "mime" TEXT,
    "props" TEXT,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS feedbacks (
    "id" TEXT PRIMARY KEY,
    "forId" TEXT NOT NULL,
    "threadId" TEXT NOT NULL,
    "value" INTEGER NOT NULL,
    "comment" TEXT,
    FOREIGN KEY ("threadId") REFERENCES threads("id") ON DELETE CASCADE
);
"""


@cl.data_layer
def _data_layer() -> SQLAlchemyDataLayer:
    HISTORY_DB.parent.mkdir(parents=True, exist_ok=True)
    try:
        paths.adopt(paths.ROOT / "data")  # installatie van vóór de aparte gegevensmap
        paths.backup()
    except OSError:
        cl.logger.exception("reservekopie mislukt")  # nooit een reden om niet te starten
    with sqlite3.connect(HISTORY_DB) as con:
        con.executescript(HISTORY_SCHEMA)
    return SQLAlchemyDataLayer(conninfo=f"sqlite+aiosqlite:///{HISTORY_DB.as_posix()}")


DEMO_PASSWORD = os.environ.get("VAIDYABOT_PASSWORD", "").strip().strip('"').strip("'")

if DEMO_PASSWORD:
    chainlit_config.features.spontaneous_file_upload.enabled = False  # de demo neemt geen artikelen aan
    # Online (bv. Hugging Face Space): inloggen met een wachtwoord, zodat niet iedereen
    # met de link vragen kan stellen op kosten van de API-sleutel.
    # Spaties of aanhalingstekens rond het geplakte geheim/wachtwoord worden genegeerd.
    @cl.password_auth_callback
    def _password_login(username: str, password: str) -> cl.User | None:
        if hmac.compare_digest(password.strip().encode(), DEMO_PASSWORD.encode()):
            return cl.User(identifier=(username.strip() or "guest")[:40])
        cl.logger.warning("login geweigerd (verkeerd wachtwoord)")
        return None
else:
    @cl.header_auth_callback
    def _auto_login(headers) -> cl.User | None:
        # Lokale één-gebruiker-app: stilzwijgend inloggen zodat gespreksgeschiedenis werkt.
        return cl.User(identifier="onderzoeker")

BOOKS = {
    "The three great works (Caraka, Suśruta, Vāgbhaṭa)": BRHATTRAYI,
    "All five works (also Mādhavanidāna and Śārṅgadhara)": list(WORKS),
    **{title: [key] for key, title in WORKS.items()},
}

MODELS = {
    "Claude Sonnet 4.5 — online, via OpenRouter": "anthropic/claude-sonnet-4.5",
    "GPT Astra — online, via OpenRouter": "openai/gpt-6-astra",
}
DEFAULT_MODEL = next(iter(MODELS))


def models() -> dict[str, str]:
    """Online is de standaard; het open-source model staat erbij zodra het geïnstalleerd is."""
    c = local_llm.config()
    return MODELS | ({f"{c['name']} — open source, on this computer": LOCAL_MODEL} if c else {})


_searcher: Searcher | None = None
_loading = threading.Lock()
_loaded = threading.Event()  # geladen, of het laden is mislukt (dan proberen we het opnieuw bij de vraag)


def get_searcher() -> Searcher:
    global _searcher
    with _loading:
        if _searcher is None:
            s = Searcher()
            s.warm_up()
            _searcher = s
    return _searcher


def _preload() -> None:
    try:
        get_searcher()
    except Exception:  # noqa: BLE001
        cl.logger.exception("vooraf laden mislukt")
    finally:
        _loaded.set()


@cl.on_app_startup
async def on_startup() -> None:
    threading.Thread(target=_preload, daemon=True).start()


# Laadbalk: de breedte toont de stap, niet de resterende tijd. Vormgeving in public/custom.css.
STEPS = {
    "load": (10, "Loading the texts and the search engine…"),
    "understand": (15, "Working out what your follow-up question refers to…"),
    "search": (30, "Searching the texts…"),
    "rank": (50, "Choosing the best passages…"),
    "start": (65, "Starting the open-source model on this computer… The first time this can take a minute."),
    "update": (50, "Installing the new version…"),
    "read": (80, "Reading the passages and writing the answer…"),
}


def progress(step: str, note: str = "") -> str:
    width, text = STEPS[step]
    return (f'<div class="vb-progress"><div class="vb-label">{text}{" " + note if note else ""}</div>'
            f'<div class="vb-track"><div class="vb-fill vb-{width}"></div></div></div>')


async def _offer_update() -> None:
    """Staat er een nieuwere versie op GitHub, dan een knop om die te installeren (alleen in de geïnstalleerde versie)."""
    if DEMO_PASSWORD or not update.supported():
        return
    if new := await asyncio.to_thread(update.check):
        await cl.Message(f"**A new version of VaidyaBot is available** ({new['version']}).\n\n{new.get('notes', '')}\n\n"
                         "Your conversations, corrections and terms are kept.",
                         actions=[cl.Action(name="install_update", payload={}, label="⬇️ Install the update")]).send()


async def _key_panel(status: str) -> None:
    await cl.Message("", elements=[cl.CustomElement(name="SleutelPaneel", props={"status": status}, display="inline")]).send()


@cl.action_callback("set_key")
async def on_set_key(action: cl.Action) -> None:
    await _key_panel("A key is already saved. Paste a new one to replace it." if openrouter.has_key()
                     else "VaidyaBot needs a key to answer questions online.")


KEY_RESULT = {
    "ok": "✅ Your key works and has been saved. You can ask your question now.",
    "unchecked": "✅ Your key has been saved, but it could not be checked: there is no connection to OpenRouter at the moment.",
    "invalid": "⚠️ OpenRouter does not accept this key, so it was not saved. Copy the whole key again, or make a new one.",
    "format": "⚠️ This does not look like an OpenRouter key. It starts with *sk-or-*. Copy the whole key and try again.",
}


@cl.action_callback("save_key")
async def on_save_key(action: cl.Action) -> None:
    if DEMO_PASSWORD:
        return  # de online demo heeft één vaste sleutel
    await cl.Message(KEY_RESULT[await asyncio.to_thread(openrouter.save_key, str(action.payload.get("key", "")))]).send()


async def _key_in_chat(message: cl.Message) -> None:
    """Sleutel toch als gewoon bericht geplakt: bewaren, maar het bericht en de gespreksnaam meteen wissen."""
    text, message.content = message.content, "🔑 *(key removed)*"
    await message.update()  # niet verwijderen: dan verdwijnt ook het antwoord van het scherm
    if run := cl.context.current_run:
        run.input = ""  # Chainlit bewaart de vraag ook hier
    result = await asyncio.to_thread(openrouter.save_key, text)
    await cl.context.emitter.init_thread("OpenRouter key")
    await cl.Message(KEY_RESULT[result] + "\n\nI removed your key from this conversation.").send()


@cl.action_callback("install_update")
async def on_install_update(action: cl.Action) -> None:
    await action.remove()
    msg = cl.Message(progress("update", "Please keep VaidyaBot open."))
    await msg.send()
    try:
        done = await asyncio.to_thread(update.install)
        msg.content = (f"✅ Updated to version {done['to']}. **Close this window and start VaidyaBot again** to use it.")
    except Exception:  # noqa: BLE001
        cl.logger.exception("update failed")
        msg.content = "⚠️ The update did not work. Your current version still works; please let Tess know."
    await msg.update()


async def _hide_when_loaded(msg: cl.Message) -> None:
    await asyncio.to_thread(_loaded.wait)
    await msg.remove()


async def _send_settings() -> None:
    settings = await cl.ChatSettings([
        cl.input_widget.Select(id="boek", label="Search in", values=list(BOOKS), initial_index=0),
        cl.input_widget.Select(id="model", label="Language model", values=list(models()), initial_index=0,
                               description="Online models are more accurate. The open-source model works without internet and "
                                           "without cost, but is slower and makes more mistakes." if local_llm.available() else None),
        cl.input_widget.MultiSelect(id="commentatoren", label="Commentators to search as well", initial=[],
                                    items={commentator_label(key): key for key in COMMENTATORS},
                                    description="Choose none to search the root texts only. The commentaries on a verse "
                                                "can always be opened from the source panel."),
        cl.input_widget.Slider(id="bronnen", label="Number of sources", initial=8, min=3, max=15, step=1),
        cl.input_widget.Switch(id="literatuur", label="Suggest further reading", initial=True,
                               description="Scholarly literature on the subject of your question, below the answer. Online models only."),
    ]).send()
    cl.user_session.set("settings", settings)


_tasks: set[asyncio.Task] = set()


def _background(coro) -> None:
    task = asyncio.create_task(coro)  # houdt de verwijzing vast, anders kan Python de taak opruimen
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


@cl.on_chat_start
async def start() -> None:
    await _send_settings()
    if not _loaded.is_set():  # bovenaan, zodat de balk meteen zichtbaar is
        loading = cl.Message(progress("load", "You can already type your question."))
        await loading.send()
        _background(_hide_when_loaded(loading))
    await cl.Message(
        '<div style="text-align:center">'
        '<img src="/public/welcome_badge.png" alt="Suśruta"/>'
        '<img src="/public/vaidyabot_text.png" alt="VaidyaBot"/></div>\n\n'
        "Welcome to **VaidyaBot**! Ask your question about the **Carakasaṃhitā**, **Suśrutasaṃhitā** or "
        "**Aṣṭāṅgahṛdaya**, in English or with Sanskrit terms.\n\n"
        "Below each answer you will find the source passages with the original Sanskrit and a "
        "proposed translation. "
        "Type **export** to save the latest results as an Excel file."
        "\n\nIn the settings (the gear icon in the message box) you choose which works and **which commentators** to search"
        + (", and whether to use an online model or an open-source model on this computer." if local_llm.available() else "."),
        actions=[cl.Action(name="add_term", payload={},
                           label="➕ Add a term to the glossary"),
                 cl.Action(name="list_terms", payload={},
                           label="📖 My terms"),
                 cl.Action(name="list_notes", payload={}, label="📝 My notes")]
        + ([] if DEMO_PASSWORD else [cl.Action(name="list_articles", payload={}, label="📚 My articles")])
        + ([cl.Action(name="open_compare", payload={}, label="🔍 Compare text versions")]
           if compare.available() else [])
        + ([] if DEMO_PASSWORD else [cl.Action(name="set_key", payload={}, label="🔑 OpenRouter key")]),
    ).send()
    if not DEMO_PASSWORD and not openrouter.has_key():
        await _key_panel("VaidyaBot needs a key to answer questions online. You only have to do this once.")
    _background(_offer_update())


@cl.on_chat_resume
async def on_resume(thread) -> None:
    """Heropend gesprek: vervolgvragen en de bronknoppen van het laatste antwoord werken weer."""
    await _send_settings()
    history, last = [], None
    for step in thread.get("steps") or []:
        meta = step.get("metadata") or {}
        turn = (json.loads(meta) if isinstance(meta, str) else meta).get("turn")
        if turn:
            history.append({**turn, "answer": (step.get("output") or "").split(SCHOLARS)[0].split(READING)[0].split(FOOTER)[0].split(NOTES_READ)[0]})
            last = step
    cl.user_session.set("history", history)
    cl.user_session.set("last_sources", None)
    if last:
        _background(_restore_sources(history[-1], last["id"]))


async def _restore_sources(turn: dict, message_id: str) -> None:
    s = await asyncio.to_thread(get_searcher)
    await asyncio.sleep(1.5)  # het gesprek zelf komt pas na on_resume bij de browser aan en wist knoppen die er al staan
    sources = []
    old = [None if c is not None else "from the previous answer" for c in turn["confidence"]]  # gesprekken van vóór de buurverzen
    for cid, conf, cited, note in zip(turn["sources"], turn["confidence"], turn["cited"], turn.get("notes") or old):
        if rec := s.by_id(cid):
            sources.append({**rec, "confidence": conf, "cited": cited, "note": note})
    if len(sources) != len(turn["sources"]) or cl.user_session.get("last_sources"):
        return  # nummering zou niet kloppen, of er is intussen al een nieuw antwoord
    _remember(sources, turn["answer"], turn["question"], turn["model"])
    cl.user_session.set("last_reading", literature.by_ids(turn.get("reading") or []))
    actions = _source_actions(sources)
    if (said := turn.get("scholars")) and not DEMO_PASSWORD:
        used = await asyncio.to_thread(articles.by_refs, said["refs"])
        cl.user_session.set("last_scholars", {"text": said["text"], "used": used} if all(used) else None)
        actions += _article_actions(used)
    for a in actions:
        await a.send(for_id=message_id)


def _remember(sources: list[dict], answer_text: str, question: str, model_label: str) -> None:
    for key, value in (("last_sources", sources), ("last_answer", answer_text),
                       ("last_query", question), ("last_model", model_label), ("last_reading", []), ("last_scholars", None)):
        cl.user_session.set(key, value)


FOOTER = "\n\n---\n**Sources**: "
NOTES_READ = "\n\n📝 *Your notes read with this question:*"
SCHOLARS = "\n\n---\n**What scholars say**: "
READING = "\n\n---\n**Further reading**: "


def _source_actions(sources: list[dict]) -> list[cl.Action]:
    actions = []
    for i, r in enumerate(sources, 1):
        mark = "✓" if r.get("cited") else "·"
        actions.append(cl.Action(name="open_source", payload={"i": i}, label=(
            f"[#{i}] {mark} {short_name(r['work'], r['commentator'])}, {r['section']} {r['chapter_n']}.{r['passage']}{f' ({c})' if (c := origin_note(r)) else ''}")))
    if sources:
        actions.append(cl.Action(name="add_note", payload={"mode": "passage"}, label="➕ A passage is missing"))
        actions.append(cl.Action(name="add_note", payload={"mode": "remark"}, label="✏️ Adjust this answer"))
        actions.append(cl.Action(name="export_report", payload={}, label="📄 Download as report (Word)"))
        actions.append(cl.Action(name="export_excel", payload={}, label="⬇ Export to Excel"))
    return actions


SCHOLARS_NOTE = "*from your own articles. These are modern interpretations, not the Sanskrit texts.*\n\n"


def _article_actions(used: list[dict | None]) -> list[cl.Action]:
    return [cl.Action(name="open_article", payload={"id": r["id"], "page": r["page"]}, label=f"[A{i}] 📚 {articles.label(r)}")
            for i, r in enumerate(used, 1) if r]


async def _add_scholars(msg: cl.Message, question: str, model: str) -> None:
    """Wat de eigen artikelen zeggen: een aparte aanvraag, zodat het antwoord uit de Sanskrietteksten er nooit door beïnvloed wordt."""
    text, used, _ = await asyncio.to_thread(articles.scholars_say, question, get_searcher(), model)
    if not text:
        return
    at = min((i for mark in (READING, FOOTER) if (i := msg.content.find(mark)) >= 0), default=len(msg.content))
    msg.content = msg.content[:at] + SCHOLARS + SCHOLARS_NOTE + text + msg.content[at:]
    msg.metadata = {"turn": {**msg.metadata["turn"], "scholars": {"text": text, "refs": [r["ref"] for r in used]}}}
    await msg.update()
    if cl.user_session.get("last_query") == question:
        cl.user_session.set("last_scholars", {"text": text, "used": used})
    for a in _article_actions(used):
        await a.send(for_id=msg.id)


async def _add_reading(msg: cl.Message, question: str) -> None:
    """Leestips komen na het antwoord, zodat niemand erop hoeft te wachten."""
    items, _ = await asyncio.to_thread(literature.further_reading, question, get_searcher())
    if not items:
        return
    head, foot = msg.content.split(FOOTER, 1)
    msg.content = head + READING + literature.as_markdown(items) + FOOTER + foot
    msg.metadata = {"turn": {**msg.metadata["turn"], "reading": [r["id"] for r in items]}}
    await msg.update()
    if cl.user_session.get("last_query") == question:  # intussen kan er al een nieuwe vraag zijn
        cl.user_session.set("last_reading", items)


@cl.on_settings_update
async def on_settings(settings: dict) -> None:
    cl.user_session.set("settings", settings)


def _source_label(r: dict) -> str:
    return f"{citation(r)} ({kind(r)})"


async def do_export() -> None:
    sources = cl.user_session.get("last_sources")
    if not sources:
        await cl.Message("There are no search results to export yet.").send()
        return
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    from datetime import datetime
    path = EXPORT_DIR / f"sources_{datetime.now():%Y%m%d_%H%M%S}.xlsx"
    pd.DataFrame(export_rows(sources)).to_excel(path, index=False)
    await cl.Message(f"Exported to {path}",
                     elements=[cl.File(name=path.name, path=str(path))]).send()


async def do_report() -> None:
    sources = cl.user_session.get("last_sources")
    answer_text = cl.user_session.get("last_answer")
    if not sources or not answer_text:
        await cl.Message("There is no answer to save as a report yet.").send()
        return
    from datetime import datetime
    path = EXPORT_DIR / f"report_{datetime.now():%Y%m%d_%H%M%S}.docx"
    build_report(path, cl.user_session.get("last_query") or "", answer_text, sources,
                 cl.user_session.get("last_model") or "", cl.user_session.get("last_reading") or [],
                 cl.user_session.get("last_scholars"))
    await cl.Message(f"Report saved as {path.name}",
                     elements=[cl.File(name=path.name, path=str(path))]).send()


def _related(r: dict) -> list[dict]:
    """Voor het bronpaneel: de commentaren op dit vers, of bij een commentaar de verzen zelf."""
    out = []
    for x in get_searcher().around(r):
        who = name_of(x["commentator"]) if x["is_commentary"] else "Root text"
        ref = f"{x['chapter_n']}.{x['passage']}"
        if n := sum(o["who"] == who and o["ref"].split(",")[0] == ref for o in out):
            ref += f", part {n + 1}"  # lange commentaren staan in stukken
        out.append({"id": x["id"], "who": who, "ref": ref,
                    "sanskrit": x["text_iast"], "translation": translation(x)[0]})
    return out


def _division(r: dict) -> list[dict]:
    """Voor het bronpaneel: welk deel van tekst en vertaling bij welk vers hoort, als de nummering midden in een zin valt."""
    near = dict(get_searcher().neighbours(r))
    own, own_en = split_verse(r), split_translation(r)
    out = []
    if own and own_en:
        out = [{"what": "End of the preceding verse", "sanskrit": own[0], "translation": own_en[0]},
               {"what": "This verse", "sanskrit": own[1], "translation": own_en[1]}]
    after = near.get("after")
    if after and (tail := split_verse(after)) and (tail_en := split_translation(after)):
        out.append({"what": f"Last part of this verse, printed at the start of {after['chapter_n']}.{after['passage']}",
                    "sanskrit": tail[0], "translation": tail_en[0]})
    return out


def _panel_props(r: dict) -> dict:
    text, lang = translation(r)
    return {
        "id": r["id"],
        "label": _source_label(r),
        "title": r["chapter_title"],
        "carriedOver": origin_note(r),
        "kind": kind(r),
        "sanskrit": r["text_iast"],
        "translation": text,
        "lang": lang,
        "variants": "; ".join(r["variant_notes"]) if r.get("variant_notes") else None,
        "corrected": r.get("corrected_fields") or [],
        "pdfLink": r.get("pdf_link"),
        "pdfPage": r.get("pdf_page"),
        "webLink": r.get("web_link"),
        "edition": r["edition"],
        "check": bool(r.get("check")) and "translation" not in (r.get("corrected_fields") or []),
        "intro": " ".join(r.get("commentator_intro") or []) or None,
        "inserted": bool(r.get("inserted_from")),
        "isCommentary": r["is_commentary"],
        "related": _related(r),
        "canCompare": compare.has_pair(r["id"]),
        "division": _division(r),
        "words": analysis(r["id"], r["text_iast"]),
    }


def _by() -> str:
    user = cl.user_session.get("user")
    return user.identifier if user else "onderzoeker"


async def _show_chapter(work: str, section: int, ch: int) -> None:
    """Hoofdstuk in het gesprek tonen; bladeren ververst hetzelfde scherm."""
    data = await cl.make_async(compare.chapter)(work, section, ch)
    props = {**data, "toc": compare.toc()}
    el = cl.user_session.get("compare_element")
    if el:
        el.props = props
        await el.update()
        return
    el = cl.CustomElement(name="VergelijkPaneel", props=props, display="inline")
    cl.user_session.set("compare_element", el)
    await cl.Message("**Compare text versions**: eTexts next to SARIT.", elements=[el]).send()


@cl.action_callback("open_compare")
async def on_open_compare(action: cl.Action) -> None:
    p = action.payload
    if not p.get("browse"):  # nieuw geopend: onderaan in het gesprek zetten
        cl.user_session.set("compare_element", None)
    toc = compare.toc()
    work = p.get("work") if p.get("work") in toc else next(iter(toc))
    sections = {s: chapters for s, _, chapters in toc[work]["sections"]}
    section = p.get("section") if p.get("section") in sections else next(iter(sections))
    ch = p.get("chapter") if p.get("chapter") in sections[section] else sections[section][0]
    await _show_chapter(work, section, ch)
    if not p.get("browse") and not cl.user_session.get("last_query"):
        # anders heet het gesprek in de zijbalk naar de interne knopnaam
        await cl.context.emitter.init_thread("Compare text versions")


@cl.action_callback("compare_source")
async def on_compare_source(action: cl.Action) -> None:
    data = await cl.make_async(compare.verse)(action.payload["id"])
    if not data:
        return
    i = next((n for n, r in enumerate(cl.user_session.get("last_sources") or [], 1)
              if r["id"] == action.payload["id"]), None)
    el = cl.CustomElement(name="VergelijkPaneel", props={**data, "back": i}, display="inline")
    await cl.ElementSidebar.set_elements([el], key=f"vgl-{action.payload['id']}")
    await cl.ElementSidebar.set_title("Compare text versions")


@cl.action_callback("save_choice")
async def on_save_choice(action: cl.Action) -> None:
    p = action.payload
    compare.save_choice(p["id"], p.get("choice") or "", p.get("note") or "", by=_by())


@cl.action_callback("export_excel")
async def on_export(action: cl.Action) -> None:
    await do_export()


@cl.action_callback("export_report")
async def on_export_report(action: cl.Action) -> None:
    await do_report()


@cl.action_callback("open_source")
async def on_open_source(action: cl.Action) -> None:
    sources = cl.user_session.get("last_sources") or []
    i = action.payload["i"]
    if not (1 <= i <= len(sources)):
        return
    r = sources[i - 1]
    props = _panel_props(r)
    props["query"] = cl.user_session.get("last_query") or ""
    props["rank"] = i
    props["conf"] = r.get("confidence")
    panel = cl.CustomElement(name="BronPaneel", props=props, display="inline")
    await cl.ElementSidebar.set_elements([panel], key=f"bron-{r['id']}")
    await cl.ElementSidebar.set_title(f"Source #{i} — {short_name(r['work'], r['commentator'])}, {r['section']} {r['chapter_n']}.{r['passage']}")


def _term_prompt(stap: int, data: dict, huidig: dict | None) -> str:
    """Promptteksten van de 3-staps termflow (via het gewone invoerveld)."""
    if stap == 1:
        hint = f" (now: *{huidig['term']}*)" if huidig else " (IAST or anglicised, e.g. *asrigdara*)"
        return f"**1/3** — Which Sanskrit term?{hint}\n\n*Type **stop** to cancel.*"
    if stap == 2:
        hint = f" (now: *{', '.join(huidig['variants'])}*)" if huidig else ""
        return (f"**2/3** — Any spelling variants of *{data['term']}*, separated "
                f"by commas (or **-** if there are none){hint}:")
    hint = f" (now: “{huidig.get('nl', '')}”)" if huidig else " (e.g. *excessive menstruation; menorrhagia*)"
    return f"**3/3** — English description of *{data['term']}*{hint}:"


async def _term_flow_input(tekst: str) -> None:
    """Verwerkt één invoer van de lopende termflow."""
    flow = cl.user_session.get("term_flow")
    if tekst.strip().lower() in ("stop", "annuleer", "cancel"):
        cl.user_session.set("term_flow", None)
        await cl.Message("Cancelled; no term was added or changed.").send()
        return
    stap, data, huidig = flow["stap"], flow["data"], flow["huidig"]
    if stap == 1:
        data["term"] = tekst.strip()
        flow["stap"] = 2
    elif stap == 2:
        data["variants"] = ([] if tekst.strip() == "-" else
                            [x.strip() for x in tekst.split(",") if x.strip()])
        flow["stap"] = 3
    else:
        data["nl"] = tekst.strip()
        cl.user_session.set("term_flow", None)
        await asyncio.to_thread(get_searcher)  # kan nog aan het laden zijn
        if huidig:  # wijziging: oude term intrekken
            retract_addition(huidig["term"])
            get_searcher().remove_lexicon_entry(huidig["term"])
        rec = save_addition(data["term"], data["variants"], data["nl"])
        get_searcher().add_lexicon_entry(data["term"], rec["variants"], data["nl"])
        await _bevestig_term(data["term"], rec, data["nl"],
                             "has been changed" if huidig else "has been added to your glossary")
        return
    cl.user_session.set("term_flow", flow)
    await cl.Message(_term_prompt(flow["stap"], data, huidig)).send()


async def _start_term_flow(huidig: dict | None) -> None:
    flow = {"stap": 1, "data": {}, "huidig": huidig}
    cl.user_session.set("term_flow", flow)
    await cl.Message(_term_prompt(1, {}, huidig)).send()


async def _bevestig_term(term: str, rec: dict, nl: str, actie: str) -> None:
    s = get_searcher()
    expansions = s.expand_query(nl or term)
    proef = f"\n\nTest: a question containing “{nl.split(';')[0].strip()}” now also searches for " \
            f"*{', '.join(expansions[:8])}*." if nl and expansions else ""
    await cl.Message(
        f"✓ **{term}** {actie} "
        f"(spellings: {len(rec['variants'])}"
        + (f", description: “{nl}”" if nl else "") + ")."
        + proef +
        "\n\nYour terms are kept separate from the original glossary and can always be "
        "undone via **📖 My terms**.").send()


@cl.action_callback("add_term")
async def on_add_term(action: cl.Action) -> None:
    await _start_term_flow(None)


@cl.action_callback("list_terms")
async def on_list_terms(action: cl.Action) -> None:
    adds = load_additions()
    if not adds:
        await cl.Message("You have not added any terms yet. "
                         "Use **➕ Add a term to the glossary**.").send()
        return
    regels = "\n".join(
        f"- **{a['term']}** — {a.get('nl') or '(no description)'} "
        f"*(variants: {', '.join(a['variants'])})*" for a in adds)
    acties = []
    for a in adds:
        acties.append(cl.Action(name="edit_term", payload={"term": a["term"]},
                                label=f"✏️ edit {a['term']}"))
        acties.append(cl.Action(name="delete_term", payload={"term": a["term"]},
                                label=f"🗑 delete {a['term']}"))
    await cl.Message(f"Your own glossary terms ({len(adds)}):\n\n{regels}",
                     actions=acties).send()


@cl.action_callback("edit_term")
async def on_edit_term(action: cl.Action) -> None:
    oud = next((a for a in load_additions() if a["term"] == action.payload["term"]), None)
    if not oud:
        return
    await _start_term_flow(oud)


@cl.action_callback("delete_term")
async def on_delete_term(action: cl.Action) -> None:
    term = action.payload["term"]
    retract_addition(term)
    await asyncio.to_thread(get_searcher)
    get_searcher().remove_lexicon_entry(term)
    await cl.Message(f"🗑 **{term}** has been removed from your glossary. "
                     "(The history is kept; you can always add it again.)").send()


# -- notities: gemiste passages en bijsturingen (rag/notes.py) ----------------
async def _note_panel(mode: str, **props) -> None:
    key = f"notes_{mode}_{len(cl.user_session.get('note_panels') or {})}"
    el = cl.CustomElement(name="NotitiePaneel", props={"panel": key, "mode": mode, **props}, display="inline")
    cl.user_session.set("note_panels", {**(cl.user_session.get("note_panels") or {}), key: el})
    await cl.Message("", elements=[el]).send()


async def _note_update(panel: str, **props) -> None:
    if el := (cl.user_session.get("note_panels") or {}).get(panel):
        el.props = {**el.props, "error": None, **props}
        await el.update()


def _note_rows() -> list[dict]:
    s = get_searcher()
    return [{**{k: n[k] for k in ("note_id", "kind", "question", "text")},
             "refs": "; ".join(citation(r) for i in n["passages"] if (r := s.by_id(i)))} for n in notes.load()]


@cl.action_callback("add_note")
async def on_add_note(action: cl.Action) -> None:
    question = cl.user_session.get("last_query") or ""
    if action.payload["mode"] == "remark":
        await _note_panel("remark", question=question)
        return
    rows = await cl.make_async(notes.sections)(get_searcher(), list(WORKS))
    await _note_panel("passage", question=question, sections=[{**r, "title": WORKS[r["work"]]} for r in rows])


@cl.action_callback("list_notes")
async def on_list_notes(action: cl.Action) -> None:
    await _note_panel("list", notes=await cl.make_async(_note_rows)())
    if not cl.user_session.get("last_query"):
        await cl.context.emitter.init_thread("My notes")


@cl.action_callback("note_lookup")
async def on_note_lookup(action: cl.Action) -> None:
    p = action.payload
    found = await cl.make_async(notes.lookup)(get_searcher(), p["work"], p["section"], p["chapter"], p["verse"])
    await _note_update(p["panel"], ref_={k: p[k] for k in ("work", "section", "chapter", "verse")},
                       found=[{"id": r["id"], "ref": citation(r), "sanskrit": r["text_iast"], "translation": translation(r)[0]} for r in found],
                       error=None if found else "This verse was not found. Please check the chapter and the verse number.")


@cl.action_callback("note_save")
async def on_note_save(action: cl.Action) -> None:
    p = action.payload
    try:
        notes.add(p["kind"], p.get("question") or "", p.get("text") or "", p.get("passages"), by=_by())
    except ValueError as e:
        await _note_update(p["panel"], error=str(e))
        return
    await _note_update(p["panel"], done={
        "passage": "Saved. This passage is now used for this question and for questions like it.",
        "remark": "Saved. VaidyaBot reads this note only with questions about this subject.",
        "rule": "Saved. VaidyaBot reads this rule with every question."}[p["kind"]] + " You find it under 📝 My notes.")


@cl.action_callback("note_edit")
async def on_note_edit(action: cl.Action) -> None:
    notes.edit(action.payload["id"], action.payload["text"])
    await _note_update(action.payload["panel"], notes=await cl.make_async(_note_rows)())


@cl.action_callback("note_delete")
async def on_note_delete(action: cl.Action) -> None:
    notes.delete(action.payload["id"])
    await _note_update(action.payload["panel"], notes=await cl.make_async(_note_rows)())


# -- eigen onderzoeksartikelen (rag/articles.py) -------------------------------
async def _article_panel(panel: str | None = None) -> None:
    rows = await asyncio.to_thread(articles.load)
    if el := (cl.user_session.get("article_panels") or {}).get(panel):
        el.props = {**el.props, "articles": rows}
        await el.update()
        return
    panels = cl.user_session.get("article_panels") or {}
    key = f"articles_{len(panels)}"
    el = cl.CustomElement(name="ArtikelPaneel", props={"panel": key, "articles": rows}, display="inline")
    cl.user_session.set("article_panels", {**panels, key: el})
    await cl.Message("", elements=[el]).send()


@cl.action_callback("list_articles")
async def on_list_articles(action: cl.Action) -> None:
    if not DEMO_PASSWORD:
        await _article_panel()
        if not cl.user_session.get("last_query"):
            await cl.context.emitter.init_thread("My articles")


@cl.action_callback("article_add")
async def on_article_add(action: cl.Action) -> None:
    if DEMO_PASSWORD:
        return  # de online demo bewaart geen artikelen van anderen
    if not openrouter.has_key():
        await _key_panel("VaidyaBot needs a key to make articles searchable.")
        return
    files = await cl.AskFileMessage("Choose one or more PDF files.", accept={"application/pdf": [".pdf"]}, max_files=10,
                                    max_size_mb=articles.MAX_MB, timeout=600).send()
    try:
        if files:
            await _add_articles(files)
            await _article_panel()
    finally:
        await cl.context.emitter.task_end()  # Chainlit laat na een uploadvraag uit een knop anders de stopknop staan


async def _add_articles(files: list) -> None:
    msg = cl.Message("⏳ Reading…")
    await msg.send()
    done = []
    for i, f in enumerate(files, 1):
        msg.content = "\n\n".join([*done, f"⏳ Reading {i} of {len(files)}: {f.name}…"])
        await msg.update()
        try:
            a = await asyncio.to_thread(articles.add, f.path, f.name)
            done.append(f"✅ {f.name}: added as *{a['author'] or 'author unknown'}{', ' + a['year'] if a['year'] else ''}, {a['title']}*.")
        except articles.ArticleError as e:
            done.append(f"⚠️ {f.name}: {e}")
        except Exception:  # noqa: BLE001
            cl.logger.exception("article failed")
            done.append(f"⚠️ {f.name}: this did not work. Check your internet connection and your OpenRouter credit, and try again.")
    await asyncio.sleep(0.5)  # anders kan het bewaren van "Reading…" dit resultaat nog inhalen
    msg.content = "\n\n".join(done) + ("\n\nPlease check author, year and title in the list, and correct them where needed, under 📚 My articles." if "✅" in "".join(done) else "")
    await msg.update()


@cl.action_callback("article_edit")
async def on_article_edit(action: cl.Action) -> None:
    await asyncio.to_thread(articles.edit, action.payload["id"], action.payload)
    await _article_panel(action.payload["panel"])


@cl.action_callback("article_delete")
async def on_article_delete(action: cl.Action) -> None:
    await asyncio.to_thread(articles.delete, action.payload["id"])
    await _article_panel(action.payload["panel"])


@cl.action_callback("open_article")
async def on_open_article(action: cl.Action) -> None:
    p = action.payload
    path = None if DEMO_PASSWORD else articles.pdf(p["id"])
    if not path:
        await cl.Message("This article is no longer in your list.").send()
        return
    el = cl.Pdf(name="Article", path=str(path), page=int(p["page"]), display="side")
    await cl.ElementSidebar.set_elements([el], key=f"art-{p['id']}-{p['page']}")
    await cl.ElementSidebar.set_title(f"Article, page {p['page']} of the PDF")


@cl.action_callback("ask_again")
async def on_ask_again(action: cl.Action) -> None:
    await _note_update(action.payload["panel"], asked=True)
    message = cl.Message(action.payload["question"], type="user_message", author=_by())
    await message.send()
    cl.user_session.set("history", [])  # de vraag staat op zichzelf; het oude antwoord hoort niet mee te sturen
    await main(message)


@cl.action_callback("save_feedback")
async def on_save_feedback(action: cl.Action) -> None:
    p = action.payload
    save_feedback(p["id"], p.get("query", ""), p["relevant"],
                  confidence=p.get("conf"), rank=p.get("rank"))


@cl.action_callback("save_correction")
async def on_save_correction(action: cl.Action) -> None:
    p = action.payload
    field = p["field"]
    if field not in FIELDS:
        return
    huidig = next((r for r in cl.user_session.get("last_sources") or [] if r["id"] == p["id"]), {})
    get_searcher().corrections.setdefault(p["id"], {})[field] = save_correction(
        p["id"], field, p["text"], old=huidig.get(field), by=_by())
    if huidig:  # zodat de bron ook bij heropenen de verbeterde tekst toont
        apply_to_record(huidig, get_searcher().corrections)
    if field == "melding":
        await cl.Message(f"🚩 Your report about the reference of {p['id']} has been recorded "
                         "for the administrator.").send()


async def do_correction(nummer: int) -> None:
    sources = cl.user_session.get("last_sources")
    if not sources or not (1 <= nummer <= len(sources)):
        await cl.Message("Ask a question first; then correct a source with e.g. **correct #2**.").send()
        return
    r = sources[nummer - 1]
    text, lang = translation(r)
    options = {"translation": (lang, text or "(no translation yet)"), "sanskrit": ("text_iast", r["text_iast"]),
               "reference": ("melding", _source_label(r))}
    veld = await cl.AskUserMessage(
        f"You are correcting **{_source_label(r)}**.\n\n"
        "What would you like to correct? Answer with **translation**, **sanskrit** or "
        "**reference** (if the location is wrong).", timeout=300).send()
    if not veld:
        return
    keuze = veld["output"].strip().lower()
    if keuze not in options:
        await cl.Message("Not recognised. Please answer with: translation, sanskrit or reference.").send()
        return
    field, huidig = options[keuze]
    nieuw = await cl.AskUserMessage(
        f"Current {keuze}:\n\n> {huidig}\n\n"
        + ("Describe what is wrong with the reference (this is reported to the administrator):"
           if keuze == "reference" else f"Type the corrected {keuze}:"), timeout=600).send()
    if not nieuw:
        return
    get_searcher().corrections.setdefault(r["id"], {})[field] = save_correction(
        r["id"], field, nieuw["output"], old=r.get(field), by=_by())
    apply_to_record(r, get_searcher().corrections)
    await cl.Message(
        f"✓ Recorded for {_source_label(r)} — "
        + ("your report goes to the administrator." if keuze == "reference"
           else f"the corrected {keuze} is shown from now on (marked as your correction).")).send()


@cl.on_stop
async def on_stop() -> None:
    local_llm.cancel()
    if stopped := cl.user_session.get("stopped"):
        stopped.set()


@cl.on_message
async def main(message: cl.Message) -> None:
    query = message.content.strip()
    if not DEMO_PASSWORD and openrouter.KEY.search(query):
        await _key_in_chat(message)
        return
    if (files := [e for e in message.elements or [] if e.path and str(e.name).lower().endswith(".pdf")]) and not DEMO_PASSWORD:
        if openrouter.has_key():
            await _add_articles(files)  # met de paperclip of gesleept; een vraag erbij wordt daarna gewoon beantwoord
        else:
            await _key_panel("VaidyaBot needs a key to make articles searchable.")
        if not query:
            await _article_panel()
            if not cl.user_session.get("last_query"):
                await cl.context.emitter.init_thread("My articles")
            return
    if cl.user_session.get("term_flow"):
        await _term_flow_input(query)
        return
    if query.lower() in ("exporteer", "export", "exporteren"):
        await do_export()
        return
    m = re.match(r"^(?:correct|corrigeer)\s*#?(\d+)$", query, flags=re.I)
    if m:
        await do_correction(int(m.group(1)))
        return

    settings = cl.user_session.get("settings") or {}
    works = BOOKS.get(settings.get("boek"), BRHATTRAYI)
    choices = models()
    model_label = settings.get("model") if settings.get("model") in choices else DEFAULT_MODEL
    model = choices[model_label]
    local = model == LOCAL_MODEL
    k = int(settings.get("bronnen", 8))
    commentators = [c for c in settings.get("commentatoren") or [] if c in COMMENTATORS]
    history = cl.user_session.get("history") or []
    # een bewerkte eerdere vraag: het gesprek gaat verder vanaf dat punt
    history = history[:next((n for n, t in enumerate(history) if t["message"] == message.id), len(history))]

    msg = cl.Message(progress("search" if _loaded.is_set() else "load"))
    await msg.send()
    loop, shown, stopped = asyncio.get_running_loop(), [], threading.Event()
    cl.user_session.set("stopped", stopped)

    def on_loop(coro) -> None:
        if stopped.is_set():
            coro.close()
            raise InterruptedError("stopped by the user")  # breekt ook de verbinding met de dienst af
        asyncio.run_coroutine_threadsafe(coro, loop).result(30)

    async def show_step(name: str) -> None:
        msg.content = progress(name, "This can take a few minutes." if local and name == "read" else "")
        await msg.update()

    def on_step(name: str) -> None:
        on_loop(show_step(name))

    def on_token(t: str) -> None:  # het antwoord verschijnt terwijl het geschreven wordt
        shown.append(t)
        on_loop(msg.stream_token(t, is_sequence=len(shown) == 1))

    def run() -> dict:
        return answer(query, get_searcher(), k=k, works=works, commentators=commentators, model=model,
                      on_token=on_token, history=history, on_step=on_step)

    try:
        result = await cl.make_async(run)()
    except asyncio.CancelledError:  # stopknop
        if not shown:
            msg.content = "Stopped before an answer was written."
            await msg.update()
        raise
    except Exception as e:  # noqa: BLE001: show the researcher a readable message, never a hanging spinner
        cl.logger.exception("answer failed")
        text, key_problem = str(e), False
        if isinstance(e, local_llm.LocalModelError):
            hint = ("The open-source model on this computer could not answer. Close other programs to free up memory and "
                    "try again, or choose an online model in the settings.")
        elif "still failing after" in text or isinstance(e, OSError) and not isinstance(e, FileNotFoundError):
            hint = ("The online service cannot be reached. Check your internet connection and try again"
                    + (", or choose the open-source model in the settings: it works offline." if local_llm.available() else "."))
        elif isinstance(e, openrouter.NoKey) or re.search(r"HTTP 40[123]\b", text):
            key_problem = True
            hint = (("There is no OpenRouter key yet." if isinstance(e, openrouter.NoKey)
                     else "The credit on your OpenRouter account has run out, or the limit of your key is reached. Add credit on "
                          "[openrouter.ai](https://openrouter.ai/settings/credits) and ask your question again."
                     if "HTTP 401" not in text else "OpenRouter no longer accepts your key. Please fill in a new one.")
                    + (" Meanwhile you can choose the open-source model in the settings." if local_llm.available() else ""))
        else:
            hint = "Something went wrong while searching or writing the answer. Please try again in a moment."
        msg.content = f"⚠️ {hint}"
        if key_problem and not DEMO_PASSWORD:
            msg.actions = [cl.Action(name="set_key", payload={}, label="🔑 OpenRouter key")]
        await msg.update()
        return

    sources, question = result["sources"], result["question"]
    _remember(sources, result["answer"], question, model_label)
    turn = {"message": message.id, "question": question, "model": model_label,
            "sources": [r["id"] for r in sources], "cited": [bool(r.get("cited")) for r in sources],
            "confidence": [r.get("confidence") for r in sources], "notes": [r.get("note") for r in sources]}
    cl.user_session.set("history", history + [{**turn, "answer": result["answer"]}])

    understood = f"*Follow-up question, understood as: {question}*\n\n" if history and question != query else ""
    used = "".join(f"\n- {n['text']}" for n in result.get("remarks") or [])
    msg.content = understood + result["answer"] + (NOTES_READ + f"\n{used}" if used else "") + (
        FOOTER + "click a button below to read the passage and, if needed, correct the translation or the Sanskrit."
        if sources else "")
    msg.metadata = {"turn": turn}  # zodat het gesprek later verder kan
    msg.actions = _source_actions(sources)
    await msg.update()
    if sources and not local and settings.get("literatuur", True):
        _background(_add_reading(msg, question))
    if not local and not DEMO_PASSWORD and articles.load():
        _background(_add_scholars(msg, question, model))
