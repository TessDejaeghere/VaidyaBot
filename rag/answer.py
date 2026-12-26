"""Answer generation with strict source citation: online via OpenRouter, or with an open-source model on this computer."""
import re
from concurrent.futures import ThreadPoolExecutor
from itertools import zip_longest

from . import followup, local_llm, notes
from .halves import split_translation, split_verse
from .hints import hints
from .openrouter import chat
from .search import Searcher, fold
from .works import ABBREVIATIONS, BRHATTRAYI, COMMENTATOR_NAMES, COMMENTATORS, NAMES, name_of, named_commentators

ANSWER_MODEL = "anthropic/claude-sonnet-4.5"
LOCAL_MODEL = "local"
# Een klein model op een gewone laptop: minder en kortere bronnen, zonder het Sanskriet (dat kost veel tijd om te lezen).
LOCAL_SOURCES, LOCAL_CHARS = 5, 1200
ROOT_SHARE, ROOT_PER_WORK, COMPARE_EXTRA = 0.5, 5, 5  # plaatsen voor verzen; bij vergelijken: per werk, en daarnaast de beste overige
LEAD_CHARS = 500
LEAD_VERSES = 2  # zoveel verzen vóór een buurvers, alleen om te tonen waar het over gaat
NEIGHBOUR_CHARS = 1500  # een langer buurstuk (proza) kost te veel; het Sanskriet en de vertaling samen

SYSTEM = """You are a philological research assistant for the classical Ayurvedic works \
(Carakasaṃhitā, Suśrutasaṃhitā, Aṣṭāṅgahṛdaya, and also Mādhavanidāna and Śārṅgadharasaṃhitā) and their \
Sanskrit commentaries.

STRICT RULES:
1. Base your answer EXCLUSIVELY on the source passages provided. Do not use any outside knowledge \
of Ayurveda, even if you think you know the answer.
2. Cite the source of EVERY statement as [#n] (the passage number). Several sources: [#1][#3].
3. If the passages do not contain the answer, say so explicitly: "This is not found in the \
passages provided." You may mention which passages are indirectly relevant. You only see a selection: never conclude \
that a work does not discuss something, only that it is not in the passages found.
4. The translations are PROPOSED machine translations and contain mistakes; when in doubt, follow \
the Sanskrit, and say so if the two differ on a point that matters.
5. Distinguish the root text (mūla) from the commentaries, and name the \
commentator whose view you report.
6. Always answer in clear English, concisely and in a scholarly tone, whatever the language of the \
question or the passages. Give Sanskrit terms in IAST.
7. Passages marked "directly before/after [#n]" are the verses next to a found passage. Use and cite them only where they help to answer the question.
8. An earlier part of the conversation may be included. It only shows what the question refers to; it is NOT a source. Everything you state must come from the passages given now, with their numbers.
9. "The three compendia" are the Carakasaṃhitā, the Suśrutasaṃhitā and the Aṣṭāṅgahṛdaya. When works are compared, treat \
each of them, say what each root text states, and do not present a commentator's view as the root text's.
10. Do not equate an ancient condition with a modern diagnosis (such as syphilis): at most say it may correspond to it.
11. Consecutive verses can treat different conditions. Do not apply the treatment in one verse to the condition in the next unless the text says so. \
"This", "that" or "she" in a verse refers to what came BEFORE it, never to the condition a later verse introduces. Where "Leads on from" is given \
with a passage, it shows what that passage is about; it is not a numbered source.
12. FORM. The first paragraph has no heading and IS the answer: one to three sentences that name the actual causes, treatments or meaning, with their sources. \
Never open with a title, or with a sentence that only announces what follows ("Caraka identifies several causes"). \
After it, give the details in at most four sections with a ### heading. Points of one or two sentences do not get a heading: put them together in one list, each starting with a **keyword**. \
Leave out a section that would only repeat the first paragraph.
13. If a term has different meanings in the passages (for example a plant and a disorder), give each meaning in the first paragraph.

TERMINOLOGY, set by the researcher. This is about wording and interpretation; it is not a source and needs no citation. \
Many of the translations do not follow it yet: then use the researcher's term yourself, without commenting on the translation. Also inside quotations: put the researcher's term \
in square brackets instead of the word in the translation.
- napuṃsaka, ṣaṇḍha, klība and tṛtīyā prakṛti as a kind of person: "third-gender person", with the Sanskrit term. Never "hermaphrodite", \
"eunuch" or "neuter". Where klība or klaibya is about potency, "impotent" and "impotence" are right.
- ṛtu is ambiguous: the recurring period can mean the menstruation itself or the fertile days after it. The \
translations often write "fertile period" where the menstruation is meant (for example bleeding "outside the ṛtu", anṛtau, is bleeding outside \
the menses). Decide from the passage which is meant and say so; if it is unclear, say that.
- ārtava, rajas, śoṇita, rakta: menstrual blood, or the woman's own contribution to conception. The texts do not always separate the two. Keep the \
Sanskrit term, say which sense the passage has, and do not turn menstrual blood into a female "seed" unless the text says bīja.
- Sex of the child: the determining factors are the day of the cycle and the proportion of the man's seed to the woman's contribution. The shape \
of the embryo or signs in the mother only let one recognise the sex; they do not determine it.
- Menstruation declines "from the fiftieth year"; do not write that it stops at fifty. For jarā and "ripened by age" write "advanced age", \
never "senile".
- basti: say which kind is meant, uttarabasti (through the urethra or into the vagina and uterus) or the rectal enema.
- raktagulma: a mass in the abdomen or uterus that resembles a pregnancy; it is not a pregnancy."""

SYSTEM_LOCAL = """You answer questions about classical Ayurvedic texts using ONLY the numbered passages you are given.
Rules:
- Every sentence with information ends with the number of its passage, like [#2].
- Use nothing that is not in the passages. If they do not answer the question, write only: "This is not found in the passages provided."
- If you name a work, copy its name from the heading of that same passage.
- Do not combine passages into a claim that no single passage makes.
- Call a napuṃsaka or ṣaṇḍha a "third-gender person", not a hermaphrodite, eunuch or neuter.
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


def _whole_verse(r: dict, after: dict | None) -> dict | None:
    """De eTexts zetten het slot van een vers vaak bij het volgende nummer (zie halves.py). Hier maken we de zinnen weer heel: het vers
    zonder het slot van het vorige, met zijn eigen slot erbij. Het vorige vers leest het model ook (zie neighbours), met dat slot."""
    own, tail = split_verse(r), split_verse(after) if after else None
    own_en = split_translation(r) if own else ("", r.get("en") or "")
    tail_en = split_translation(after) if tail else None
    if not own and not tail or own and not own_en or not own_en[1]:
        return None  # niets aan de hand, of de vertaling is niet gesplitst
    out = {"sanskrit": own[1] if own else r["text_iast"], "translation": own_en[1]}
    if tail and tail_en:
        out["sanskrit"] += f" {tail[0]}"
        out["translation"] = f"{out['translation']} {tail_en[0]}".strip()  # leeg als het vers in zijn geheel vertaald is
    return out


OLD_TERM = re.compile(r"\b(neuter|eunuch|hermaphrodite)(s?)\b(?! (?:gender|form|noun|word|ending))( (?:being|person|child|embryo|fetus|offspring)s?\b)?", re.I)


def _researchers_term(text: str, sanskrit: str) -> str:
    """De term van de onderzoeker in wat het model leest, tussen haken zoals in een aangepast citaat. De vertaling zelf blijft zoals ze is."""
    if not re.search("napuṃs|ṣaṇḍ|klīb|klaib|tṛtīyā", sanskrit):
        return text
    return OLD_TERM.sub(lambda m: f"[third-gender]{m[3]}" if m[3] else f"[third-gender person{m[2]}]", text)


def _lead(r: dict, searcher: Searcher, verses: int) -> str:
    """De vertaling van de verzen vóór een buurvers. Zo'n vers zegt vaak "dit" of "zij" zonder het onderwerp te noemen: "behandel dit als
    raktapitta" (Su. Śā. 2.20) gaat over het overmatige bloeden van 2.18, niet over de amenorroe van 2.21."""
    lines, x = [], r
    for _ in range(verses):
        prev = dict(searcher.neighbours(x)).get("before")
        if not prev or not prev["poem"]:
            break
        whole = _whole_verse(prev, x)
        text = whole["translation"] if whole else translation(prev)[0]
        if not text or len(text) > LEAD_CHARS:
            break
        lines.insert(0, _researchers_term(text, prev['text_iast']))  # zonder versnummer: dat zou het model als bron aanhalen
        x = prev
    return " ".join(lines)


def _doubt(r: dict) -> str:
    """De opmerking bij een twijfelachtige vertaling, behalve als de onderzoeker ze zelf verbeterd heeft."""
    if {"translation", "en"} & set(r.get("corrected_fields") or []):
        return ""
    return next((f" [Doubtful translation: {c[6:]}]" for c in r.get("check") or [] if c.startswith("note: ")), "")


def _context_block(i: int, r: dict) -> str:
    text, lang = translation(r)
    beside = f", {r['beside']}" if r.get("beside") else ""
    head = f"[#{i}] {citation(r)} ({kind(r)}{beside})"
    if r.get("lead"):
        head += f"\nLeads on from: {r['lead']}"
    if whole := r.get("whole"):
        return f"{head}\nSanskrit: {whole['sanskrit']}\nTranslation (English, proposed): {_researchers_term(whole['translation'], whole['sanskrit'])}{_doubt(r)}"
    tr = f"\nTranslation ({'English' if lang == 'en' else 'Dutch'}, proposed): {_researchers_term(text, r['text_iast'])}{_doubt(r)}" if text else ""
    return f"{head}\nSanskrit: {r['text_iast']}{tr}"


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
                out.append({**x, "confidence": None, "note": "neighbouring verse", "beside": f"directly {where} [#{i}]" + ("; its 'this' or 'in that condition' means what [#%d] describes" % i if where == "after" else "")})
    return out


def named_works(query: str) -> list[str]:
    """Werken die de vraag noemt: bij naam, met een afkorting (SS, CS, AHS) of samen als "the three compendia"."""
    q = fold(query)
    if re.search(r"b[r]?r?i?hat ?tra[iy]|(?:three|3|major|great) (?:classical |major |great |ayurvedic )*(?:compendia|treatises|works|texts|samhitas)|drie (?:werken|teksten|compendia)", q):
        return list(BRHATTRAYI)
    return [w for w, name in NAMES.items() if re.search(name, q) or re.search(ABBREVIATIONS.get(w, r"(?!)"), query)]


def with_named(query: str, commentators: list[str] | None) -> list[str] | None:
    """De gekozen commentaren, met die waar de vraag zelf naar vraagt erbij. None = alle."""
    return None if commentators is None else list(dict.fromkeys([*commentators, *named_commentators(query)]))


def find(query: str, searcher: Searcher, k: int = 8, works: list[str] | None = None, commentators: list[str] | None = None,
         backend: str | None = None, on_step=None, use_hints: bool = True) -> tuple[list[dict], float]:
    """(passages, kosten). Een deel van de plaatsen is voor de verzen zelf: anders verdringen de commentaren ze.
    Noemt de vraag meerdere werken, dan krijgt elk werk eigen plaatsen (gemeten met scripts/eval_coverage.py)."""
    terms, wording, cost = [], "", 0.0
    if use_hints:
        with ThreadPoolExecutor(1) as pool:
            pool.submit(searcher.query_vec, query, backend)  # intussen al klaarzetten; een fout komt bij het zoeken zelf naar boven
            terms, wording, cost = hints(query)
    how = {"backend": backend, "terms": terms, "wording": wording}
    asked = named_commentators(query)
    commentators = with_named(query, commentators)
    named = [w for w in named_works(query) if works is None or w in works]
    scope = named or [w for w in dict.fromkeys(COMMENTATORS[c][2] for c in asked) if works is None or w in works] or works
    literal = searcher.literal(query, scope, commentators, asked, backend)

    def complete(found: list[dict]) -> list[dict]:  # zeldzame woorden uit de vraag gaan voor: daar vraagt men naar
        ids = {r["id"] for r in literal}
        return literal + [r for r in found if r["id"] not in ids]

    if not use_hints:  # offline: de zoeklijsten zijn zwakker, dus daar beslist de rangschikker (zoals gemeten met eval_ranking.py)
        how["commentators"] = commentators
        if len(named) > 1:
            columns = [searcher.search(query, k=3, works=[w], on_step=on_step, **how) for w in named]
            return complete([r for row in zip_longest(*columns) for r in row if r]), cost
        return complete(searcher.search(query, k=k, works=scope, on_step=on_step, **how)), cost

    def verses(n: int, only: list[str] | None) -> list[dict]:
        return searcher.search(query, k=n, works=only, commentators=[], rerank=False, **how)

    if len(named) > 1:  # vergelijken
        columns = [verses(ROOT_PER_WORK, [w]) for w in named]
        extra = COMPARE_EXTRA
    elif re.search(COMMENTATOR_NAMES, fold(query)):  # gevraagd naar een commentator: geen voorrang voor de verzen
        columns, extra = [], k
    else:
        columns = [verses(round(k * ROOT_SHARE), scope)]
        extra = k + 2 - len(columns[0])
    root = [r for row in zip_longest(*columns) for r in row if r]
    ids = {r["id"] for r in root}
    # zonder zoekhulp: zo blijft altijd ook staan wat de vraag zelf vindt, hoe de hulp ook uitvalt
    ranked = searcher.search(query, k=k, works=scope, commentators=commentators, backend=backend, on_step=on_step)
    rest = [r for r in ranked if r["id"] not in ids][:extra]
    if len(named) > 1:  # per werk bij elkaar, zodat het model ze niet verwisselt
        return sorted(complete(root + rest), key=lambda r: named.index(r["work"])), cost
    return complete([r for row in zip_longest(root, rest) for r in row if r]), cost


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
    with ThreadPoolExecutor(1) as pool:  # de notities zoeken terwijl we in de teksten zoeken
        job = pool.submit(notes.matching, query, searcher, "local" if local else None)
        sources, cost = find(query, searcher, k, works, commentators, "local" if local else None, step, use_hints=not local)
        mine = job.result()
    extra += cost
    if keep:  # passages waar de vervolgvraag over gaat, staan vooraan
        kept = [next((r for r in sources if r["id"] == i), None) or searcher.by_id(i) for i in keep]
        kept = [{"confidence": None, **r, "note": "from the previous answer"} for r in kept if r]
        ids = {r["id"] for r in kept}
        sources = kept + [r for r in sources if r["id"] not in ids][:max(k - len(kept), 2)]
    pinned = {i: None for n in mine["passage"] for i in n["passages"]}
    if works:
        pinned = {i: None for i in pinned if i.split(".")[0] in works}
    if pinned:  # door de onderzoeker bij zulke vragen gezet: altijd erbij, vooraan
        have = {r["id"]: r for r in sources}
        first = [have.get(i) or searcher.by_id(i) for i in pinned]
        sources = [{"confidence": None, **r, "note": "added by you"} for r in first if r] + [r for r in sources if r["id"] not in pinned]
    if not sources:
        return {"answer": "No relevant passages found.", "sources": [], "cost": extra, "question": query}
    step("start" if local and not local_llm.running() else "read")

    found = len(sources)
    if not local:  # een klein model op een laptop zou hier te lang over lezen
        sources = sources + _neighbours(sources, searcher)
    read = sources[:LOCAL_SOURCES] if local else sources
    if not local:
        for r in read:
            r["whole"] = _whole_verse(r, dict(searcher.neighbours(r)).get("after"))
            if r["poem"] and r.get("beside"):  # een vers erna volgt op het gevonden vers: dat ene volstaat
                r["lead"] = _lead(r, searcher, LEAD_VERSES if r["beside"].startswith("directly before") else 1)
    context = "\n\n".join((_short_block if local else _context_block)(i, r) for i, r in enumerate(read, 1))
    messages = [{"role": "system", "content": SYSTEM_LOCAL if local else SYSTEM},
                {"role": "user", "content": f"SOURCE PASSAGES:\n\n{context}\n\n"
                 + (f"EARLIER IN THE CONVERSATION (context only, not a source):\n\n{followup.conversation(history, 1500)}\n\n"
                    if history and not local else "")
                 + notes.as_prompt(mine)
                 + f"QUESTION: {query}"
                 + (f"\n(The researcher's own words: {asked})" if asked != query and not local else "")
                 + ("\n\nAnswer in ENGLISH (translate any Dutch), with the passage number [#n] after every statement." if local else "")}]
    if local:
        text, cost = local_llm.chat(messages, on_token=on_token), 0.0
    else:
        text, cost = chat(messages, model=model, max_tokens=10000, on_token=on_token)

    text = re.sub(r"\A\s*#{1,6} [^\n]*\n+", "", text)  # het antwoord begint meteen, zonder titel (regel 12)
    text = re.sub(r"(?m)^#{1,2} ", "### ", text)
    cited = {int(m) for m in re.findall(r"#(\d+)", " ".join(re.findall(r"\[#[^\]]*\]", text)))}
    warnings = []
    if unknown := sorted(n for n in cited if not 1 <= n <= len(read)):
        warnings.append(f"The answer refers to {', '.join(f'[#{n}]' for n in unknown)}, but the model was not given such a passage. "
                     "Do not rely on those statements.")
    if not cited and "not found in the passages" not in text.lower():
        warnings.append("This answer contains no source references. Check it against the passages below.")
    if local and len(sources) > len(read):
        warnings.append(f"The open-source model read the first {len(read)} of the {len(sources)} passages below.")
    for i, r in enumerate(sources, 1):
        r["cited"] = i in cited
    # buurverzen die het antwoord niet gebruikt, tonen we niet; de overige schuiven op naar een aansluitend nummer
    shown = [i for i, r in enumerate(sources, 1) if i <= found or r["cited"]]
    number = {old: new for new, old in enumerate(shown, 1)}
    text = re.sub(r"\[#[^\]]*\]", lambda m: re.sub(r"#(\d+)", lambda d: f"#{number.get(int(d[1]), int(d[1]))}", m[0]), text)
    sources = [sources[i - 1] for i in shown]
    return {"answer": text + "".join(f"\n\n*Note: {n}*" for n in warnings), "sources": sources, "cost": cost + extra,
            "question": query, "remarks": mine["rule"] + mine["remark"],
            "commentators": with_named(query, commentators)}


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
