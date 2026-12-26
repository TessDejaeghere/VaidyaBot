"""Answer generation with strict source citation: online via OpenRouter, or with an open-source model on this computer."""
import re

from . import followup, local_llm
from .openrouter import chat
from .search import Searcher, fold
from .works import NAMES, WORKS, name_of

ANSWER_MODEL = "anthropic/claude-sonnet-4.5"
LOCAL_MODEL = "local"
# Een klein model op een gewone laptop: minder en kortere bronnen, zonder het Sanskriet (dat kost veel tijd om te lezen).
LOCAL_SOURCES, LOCAL_CHARS = 5, 1200
NEIGHBOUR_CHARS = 1500  # een langer buurstuk (proza) kost te veel; het Sanskriet en de vertaling samen

SYSTEM = """You are a philological research assistant for the classical Ayurvedic works \
(Carakasaṃhitā, Suśrutasaṃhitā, Aṣṭāṅgahṛdaya, and also Mādhavanidāna and Śārṅgadharasaṃhitā) and their \
Sanskrit commentaries.

STRICT RULES:
1. Base your answer EXCLUSIVELY on the source passages provided. Do not use any outside knowledge \
of Ayurveda, even if you think you know the answer.
2. Cite the source of EVERY statement as [#n] (the passage number). Several sources: [#1][#3].
3. If the passages do not contain the answer, say so explicitly: "This is not found in the \
passages provided." You may mention which passages are indirectly relevant.
4. The translations are PROPOSED machine translations and contain mistakes; when in doubt, follow \
the Sanskrit, and say so if the two differ on a point that matters.
5. Distinguish the root text (mūla) from the commentaries, and name the \
commentator whose view you report.
6. Always answer in clear English, concisely and in a scholarly tone, whatever the language of the \
question or the passages. Give Sanskrit terms in IAST.
7. Passages marked "directly before/after [#n]" are the verses next to a found passage. Use and cite them only where they help to answer the question.
8. An earlier part of the conversation may be included. It only shows what the question refers to; it is NOT a source. Everything you state must come from the passages given now, with their numbers."""

SYSTEM_LOCAL = """You answer questions about classical Ayurvedic texts using ONLY the numbered passages you are given.
Rules:
- Every sentence with information ends with the number of its passage, like [#2].
- Use nothing that is not in the passages. If they do not answer the question, write only: "This is not found in the passages provided."
- If you name a work, copy its name from the heading of that same passage.
- Do not combine passages into a claim that no single passage makes.
- Write in English, at most 200 words. Some passages are in Dutch: translate what you use."""


def kind(r: dict) -> str:
    return f"commentary by {name_of(r['commentator'])}" if r["is_commentary"] else ("verse" if r["poem"] else "prose")


def book(r: dict) -> str:
    return r["book"]


def translation(r: dict) -> tuple[str | None, str]:
    """(tekst, veld): Engels als het er is, anders de oudere Nederlandse vertaling."""
    return (r["nl"], "nl") if r.get("nl") and not r.get("en") else (r.get("en"), "en")


def citation(r: dict) -> str:
    return f"{book(r)}, {r['section']} {r['chapter_n']}.{r['passage']}"


def origin_note(r: dict) -> str:
    """Hoe een passage erbij kwam als ze niet zelf gevonden is: uit het vorige antwoord, of als buurvers. De score van de rangschikker tonen we niet:
    die zegt niets over betrouwbaarheid (juiste verzen krijgen soms 3%). Hij blijft wel bewaard bij 👍/👎."""
    return r.get("note") or ""


def _context_block(i: int, r: dict) -> str:
    text, lang = translation(r)
    tr = f"\nTranslation ({'English' if lang == 'en' else 'Dutch'}, proposed): {text}" if text else ""
    beside = f", {r['beside']}" if r.get("beside") else ""
    return f"[#{i}] {citation(r)} ({kind(r)}{beside})\nSanskrit: {r['text_iast']}{tr}"


def _short_block(i: int, r: dict) -> str:
    text = translation(r)[0] or r["text_iast"]
    if len(text) > LOCAL_CHARS:
        text = text[:LOCAL_CHARS].rsplit(" ", 1)[0] + " […]"
    return f"[#{i}] {citation(r)} ({kind(r)}): {text}"


def _neighbours(sources: list[dict], searcher: Searcher) -> list[dict]:
    """De verzen net voor en na de gevonden passages, voor zover nog niet gevonden."""
    seen, out = {r["id"] for r in sources}, []
    for i, r in enumerate(sources, 1):
        for where, x in searcher.neighbours(r):
            if x["id"] not in seen and len(x["text_iast"]) + len(translation(x)[0] or "") <= NEIGHBOUR_CHARS:
                seen.add(x["id"])
                out.append({**x, "confidence": None, "note": "neighbouring verse", "beside": f"directly {where} [#{i}]"})
    return out


def _named_works(query: str, sources: list[dict], searcher: Searcher, k: int, works: list[str] | None, how: dict) -> list[dict]:
    """Noemt de vraag een werk of auteur, dan komt minstens een deel van de passages daaruit."""
    named = [w for w, name in NAMES.items() if re.search(name, fold(query)) and (works is None or w in works)]
    if not named or len(named) == len(works or WORKS) or works and len(works) == 1:
        return sources
    need = max(2, round(0.7 * k / len(named)))
    chosen, place = [], {}
    for w in named:
        have = [r for r in sources if r["work"] == w]
        found = have if len(have) >= need else searcher.search(query, k=need, works=[w], **how)
        place |= {r["id"]: i for i, r in enumerate(found)}
        chosen += found
    ids = {r["id"] for r in chosen}
    chosen += [r for r in sources if r["id"] not in ids][:max(0, k - len(chosen))]
    return sorted(chosen, key=lambda r: place.get(r["id"], k))[:max(k, need * len(named))]


def answer(query: str, searcher: Searcher, k: int = 8,
           works: list[str] | None = None, commentators: list[str] | None = None,
           model: str = ANSWER_MODEL, on_token=None, history: list[dict] | None = None, on_step=None) -> dict:
    """history: eerdere beurten (zie followup.py). on_step(naam) meldt de voortgang: understand, search, rank, read."""
    local = model == LOCAL_MODEL
    step = on_step or (lambda name: None)
    asked, keep, extra = query, [], 0.0
    if history:
        step("understand")
        query, keep, extra = followup.rewrite(query, history, local=local)
    step("search")
    how = {"commentators": commentators, "backend": "local" if local else None}
    sources = searcher.search(query, k=k, works=works, on_step=step, **how)
    sources = _named_works(query, sources, searcher, k, works, how)
    if keep:  # passages waar de vervolgvraag over gaat, staan vooraan
        kept = [next((r for r in sources if r["id"] == i), None) or searcher.by_id(i) for i in keep]
        kept = [{"confidence": None, **r, "note": "from the previous answer"} for r in kept if r]
        ids = {r["id"] for r in kept}
        sources = kept + [r for r in sources if r["id"] not in ids][:max(k - len(kept), 2)]
    if not sources:
        return {"answer": "No relevant passages found.", "sources": [], "cost": extra, "question": query}
    step("start" if local and not local_llm.running() else "read")

    found = len(sources)
    if not local:  # een klein model op een laptop zou hier te lang over lezen
        sources = sources + _neighbours(sources, searcher)
    read = sources[:LOCAL_SOURCES] if local else sources
    context = "\n\n".join((_short_block if local else _context_block)(i, r) for i, r in enumerate(read, 1))
    messages = [{"role": "system", "content": SYSTEM_LOCAL if local else SYSTEM},
                {"role": "user", "content": f"SOURCE PASSAGES:\n\n{context}\n\n"
                 + (f"EARLIER IN THE CONVERSATION (context only, not a source):\n\n{followup.conversation(history, 1500)}\n\n"
                    if history and not local else "")
                 + f"QUESTION: {query}"
                 + (f"\n(The researcher's own words: {asked})" if asked != query and not local else "")
                 + ("\n\nAnswer in ENGLISH (translate any Dutch), with the passage number [#n] after every statement." if local else "")}]
    if local:
        text, cost = local_llm.chat(messages, on_token=on_token), 0.0
    else:
        text, cost = chat(messages, model=model, max_tokens=10000, on_token=on_token)

    cited = {int(m) for m in re.findall(r"#(\d+)", " ".join(re.findall(r"\[#[^\]]*\]", text)))}
    notes = []
    if unknown := sorted(n for n in cited if not 1 <= n <= len(read)):
        notes.append(f"The answer refers to {', '.join(f'[#{n}]' for n in unknown)}, but the model was not given such a passage. "
                     "Do not rely on those statements.")
    if not cited and "not found in the passages" not in text.lower():
        notes.append("This answer contains no source references. Check it against the passages below.")
    if local and len(sources) > len(read):
        notes.append(f"The open-source model read the first {len(read)} of the {len(sources)} passages below.")
    for i, r in enumerate(sources, 1):
        r["cited"] = i in cited
    # buurverzen die het antwoord niet gebruikt, tonen we niet; de overige schuiven op naar een aansluitend nummer
    shown = [i for i, r in enumerate(sources, 1) if i <= found or r["cited"]]
    number = {old: new for new, old in enumerate(shown, 1)}
    text = re.sub(r"\[#[^\]]*\]", lambda m: re.sub(r"#(\d+)", lambda d: f"#{number.get(int(d[1]), int(d[1]))}", m[0]), text)
    sources = [sources[i - 1] for i in shown]
    return {"answer": text + "".join(f"\n\n*Note: {n}*" for n in notes), "sources": sources, "cost": cost + extra,
            "question": query}


def export_rows(sources: list[dict]) -> list[dict]:
    """Flat rows for CSV/Excel export."""
    return [{
        "book": book(r), "section": r["section"], "chapter": r["chapter_n"],
        "passage": r["passage"], "type": kind(r),
        "cited": r.get("cited", False),
        "sanskrit": r["text_iast"], "translation": translation(r)[0] or "",
        "translation_language": ("English" if translation(r)[1] == "en" else "Dutch") if translation(r)[0] else "",
        "edition": r["edition"],
    } for r in sources]
