"""Hybrid retrieval: FTS5 BM25 + dense e5 embeddings + RRF + cross-encoder confidence."""
import json
import re
import sqlite3
import unicodedata
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np

from .corrections import apply_to_record, load_corrections
from .feedback import load_feedback, load_query_vecs, save_query_vecs
from .lexicon_extra import base_list, glossary, iast, load_changes
from .works import COMMENTATOR_NAMES, NAMES

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "data" / "index_etexts"
LEXICON_NL = ROOT / "data" / "lexicon_nl.json"
TRANSLATIONS = ROOT / "data" / "translations_en"
PAIRS = ROOT / "data" / "compare"  # eTexts-vers <-> SARIT-vers
PAGE_MAPS = ROOT / "data" / "page_maps"

RRF_K = 60
RERANKER = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
LOCAL_EMBEDDER = "intfloat/multilingual-e5-small"
SEARCH_MODELS = ROOT / "models" / "search"  # meegeleverde kopieën, zodat zoeken ook zonder internet kan
# Een 👍/👎 geldt alleen voor (bijna) dezelfde vraag. Bij 0.38 lekte één 👍 uit de demo
# ("waar in de SS gaat het over garbha?" → Su Śā 5.45) naar elke zwangerschapsvraag
# (text-embedding-3-large: verwante maar andere vragen ~0.40-0.46, parafrases ~0.75+).
FEEDBACK_SIM = {"openai": 0.75, "local": 0.92}  # e5 ligt veel hoger: niet-verwant al ~0.75
FEEDBACK_BOOST = 0.05  # RRF-schaal: één 👍 weegt zwaarder dan een #1-positie in één kanaal
# Na reranking: 👍/👎 verschuift de sorteersleutel, maar overschrijft de confidence niet meer.
FEEDBACK_SORT_BONUS = 0.20
FEEDBACK_SORT_PENALTY = 0.50

COLUMNS = ["rowid", "id", "work", "commentator", "book", "author", "section", "section_n", "chapter_n",
           "chapter_title", "passage", "first", "last", "poem", "is_commentary", "text_iast",
           "edition", "variant_notes", "commentator_intro", "inserted_from"]


def load_translations() -> dict[str, dict]:
    """{id: {"en", "check"}}; check = wat de automatische controle opmerkte."""
    out = {}
    for f in sorted(TRANSLATIONS.glob("*.jsonl")):
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                out[r["id"]] = {"en": r["en"], "check": r.get("check") or []}
    return out


def load_pairs() -> dict[str, str]:
    """{SARIT-id: eTexts-id} voor verzen die in beide edities staan."""
    out = {}
    for f in PAIRS.glob("*.jsonl"):
        with f.open(encoding="utf-8") as fh:
            for line in fh:
                r = json.loads(line)
                if r["etexts"] and r["huidig"]:
                    out[r["huidig"]] = r["etexts"]
    return out


def model_path(name: str) -> str:
    local = SEARCH_MODELS / name.split("/")[-1]
    return str(local) if local.exists() else name


def fold(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def loose(s: str) -> str:
    s = fold(s)
    for a, b in (("sh", "s"), ("ch", "c"), ("ri", "r"), ("ee", "i"), ("oo", "u"), ("w", "v")):
        s = s.replace(a, b)
    return re.sub(r"[^a-z]", "", s)


# Engelse woorden die toevallig ook als letterreeks in het Sanskriet staan (geteld over de woorden van de vertalingen)
ENGLISH = set("""acidity again alkali anger animal ankle ankles apart arise arisen arises arose aside buddhism buddhist cakes canal cases
cavity cures dates enema grant grasp habit hairy human organ latin later limit linen lines listen lives makes mango mantra mantras marks named
names nasal nature navel north paste range rapid recite rises rites river saliva scanty sesame seven sides since sites small snake snakes
state steps strain strike study taken takes taste tastes there thigh times timing travel under until urges urine valid vital""".split())
NOT_A_TOPIC = "|".join([COMMENTATOR_NAMES, *NAMES.values()])  # de naam van een werk of commentator zegt niet waarover de vraag gaat
RARE = 60  # een woord in meer passages is niet zeldzaam: dat vindt de gewone zoekfunctie wel


def similarity(matrix: np.ndarray, qv: np.ndarray, block: int = 4096) -> np.ndarray:
    """Gelijkenis van elke rij met de vraag. De online index staat als int8 (vier keer kleiner): per blok omrekenen.
    Die waarden zijn alleen onderling vergelijkbaar, wat volstaat voor de rangorde."""
    if matrix.dtype != np.int8:
        return matrix @ qv
    out = np.empty(len(matrix), dtype=np.float32)
    for i in range(0, len(matrix), block):
        out[i:i + block] = matrix[i:i + block].astype(np.float32) @ qv
    return out


class Searcher:
    def __init__(self, backend: str = "auto", use_reranker: bool = True):
        self.con = sqlite3.connect(INDEX / "chunks.db", check_same_thread=False)
        if backend == "auto":
            backend = "openai" if (INDEX / "embeddings_openai.npy").exists() else "local"
        self.backend = backend  # standaard; per vraag te overschrijven in search()
        self._spaces: dict[str, tuple] = {}
        meta = self.con.execute("SELECT work, coalesce(commentator, ''), first IS NOT NULL FROM chunks ORDER BY rowid").fetchall()
        self._works = np.array([m[0] for m in meta])
        self._commentators = np.array([m[1] for m in meta])
        self._content = np.array([bool(m[2]) for m in meta])  # slotformules ("thus ends chapter …") nooit als bron
        self._space(backend)
        self.base_lexicon = base_list()
        self.lexicon_nl = json.loads(LEXICON_NL.read_text(encoding="utf-8")) if LEXICON_NL.exists() else {}
        self.refresh_lexicon()
        self.use_reranker = use_reranker
        self.translations = load_translations()
        self.from_sarit = load_pairs()
        self.to_sarit = {e: h for h, e in self.from_sarit.items()}  # de PDF-pagina's volgen de SARIT-nummering
        self.page_maps: dict[str, dict] = {}
        for w in ("sushruta", "caraka", "astangahrdaya"):
            f = PAGE_MAPS / f"{w}.json"
            if f.exists():
                self.page_maps[w] = json.loads(f.read_text(encoding="utf-8"))["pages"]
        esu = PAGE_MAPS / "esushruta_urls.json"
        self.esushruta_urls = json.loads(esu.read_text(encoding="utf-8")) if esu.exists() else {}
        self.corrections = load_corrections()

    def _space(self, backend: str) -> tuple:
        """(modelnaam, matrix Sanskriet, matrix vertalingen of None) van één zoekindex; "local" werkt zonder internet."""
        if backend not in self._spaces:
            base, tr = {"openai": ("embeddings_openai", "embeddings_openai_tr"),
                        "local": ("embeddings_local", "embeddings_local_tr")}[backend]
            emb = np.load(INDEX / f"{base}.npy")
            n = self.con.execute("SELECT count(*) FROM chunks").fetchone()[0]
            if len(emb) != n:
                raise RuntimeError(f"index {base} has {len(emb)} rows, expected {n}: rebuild it")
            f = INDEX / f"{tr}.npy"
            emb_tr = np.load(f) if f.exists() else None
            model = json.loads((INDEX / f"{base}_meta.json").read_text())["model"]
            self._spaces[backend] = (model, emb, emb_tr if emb_tr is not None and emb_tr.shape == emb.shape else None)
        return self._spaces[backend]

    @cached_property
    def _embedder(self):
        from sentence_transformers import SentenceTransformer
        return SentenceTransformer(model_path(LOCAL_EMBEDDER))

    @cached_property
    def _reranker(self):
        from sentence_transformers import CrossEncoder
        return CrossEncoder(model_path(RERANKER))

    def warm_up(self) -> None:
        """Het zware laadwerk vooraf, zodat de eerste vraag niet hoeft te wachten."""
        self._reranker.predict([("a", "b")])

    def by_id(self, chunk_id: str) -> dict | None:
        row = self.con.execute("SELECT rowid FROM chunks WHERE id=?", (chunk_id,)).fetchone()
        return self._record(row[0]) if row else None

    def neighbours(self, rec: dict) -> list[tuple[str, dict]]:
        """De passage net voor en net na een grondtekst, in hetzelfde hoofdstuk: een uitleg loopt vaak over meerdere verzen."""
        if rec["is_commentary"] or rec["first"] is None:
            return []
        out = []
        for where, rowid in (("before", rec["rowid"] - 1), ("after", rec["rowid"] + 1)):
            if self.con.execute("SELECT 1 FROM chunks WHERE rowid=? AND work=? AND section_n=? AND chapter_n=? AND is_commentary=0 "
                                "AND first IS NOT NULL", (rowid, rec["work"], rec["section_n"], rec["chapter_n"])).fetchone():
                out.append((where, self._record(rowid)))
        return out

    def around(self, rec: dict) -> list[dict]:
        """Bij een grondtekst: de commentaren op dat vers. Bij een commentaar: de verzen waar het over gaat."""
        if rec["first"] is None:
            return []
        rows = self.con.execute(
            "SELECT rowid FROM chunks WHERE work=? AND section_n=? AND chapter_n=? AND is_commentary=? "
            "AND first<=? AND last>=? ORDER BY rowid LIMIT 12",
            (rec["work"], rec["section_n"], rec["chapter_n"], int(not rec["is_commentary"]), rec["last"], rec["first"])).fetchall()
        return [self._record(r) for r, in rows]

    def refresh_lexicon(self) -> None:
        """Glossarium met de wijzigingen van de onderzoeker; ongewijzigde termen blijven precies zoals ze zijn."""
        base, changed = {e["term"]: e for e in self.base_lexicon}, load_changes()
        self.lexicon = [base[r["id"]] if r["status"] == "list" else
                        {"term": r["term"], "variants": r["variants"], "loose": loose(r["term"]), "glosses_en": [r["description"]]}
                        for r in glossary(self.base_lexicon) if r["status"] != "hidden"]
        self._changed_terms = set(changed)

    # -- query expansion -----------------------------------------------------
    def expand_query(self, query: str) -> list[str]:
        """Sanskrit term variants from the lexicon matching the query literally
        or via English/Dutch glosses."""
        q_loose = loose(query)
        q_words = set(re.findall(r"[a-z]+", fold(query)))
        terms: list[str] = []
        for e in self.lexicon:
            hit = e["loose"] and e["loose"] in q_loose
            if not hit:
                glosses = " ".join(e["glosses_en"]) + " " + ("" if e["term"] in self._changed_terms else self.lexicon_nl.get(e["term"], ""))
                gloss_words = set(re.findall(r"[a-z]+", fold(glosses)))
                # gloss overlap on >=1 informative word (len>3) from the query
                hit = any(w in gloss_words for w in q_words if len(w) > 3)
            if hit:
                terms.extend(v for v in e["variants"] if len(v) >= 4)
        return sorted(set(terms))

    # -- channels ------------------------------------------------------------
    def _mask(self, works: list[str] | None, commentators: list[str] | None) -> np.ndarray:
        """Welke passages meedoen. Vooraf filteren, anders verdringen andere werken het gekozen werk."""
        mask = self._content & np.isin(self._works, works) if works else self._content
        return mask if commentators is None else mask & np.isin(self._commentators, ["", *commentators])

    def bm25(self, query: str, expansions: list[str], limit: int, mask: np.ndarray | None = None) -> list[tuple[int, float]]:
        phrases = [w for w in re.findall(r"[^\s,;|]+", fold(query)) if len(w) >= 3]
        phrases += [v for v in expansions if len(v) >= 3]
        if not phrases:
            return []
        match = " OR ".join('"' + p.replace('"', "") + '"' for p in dict.fromkeys(phrases))
        rows = self.con.execute(
            "SELECT rowid, bm25(chunks_fts) FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts)", (match,))
        out = []
        for rowid, s in rows:
            if mask is None or mask[rowid]:
                out.append((rowid, -s))  # bm25() is negative-better
                if len(out) == limit:
                    break
        return out

    def _plain_english(self) -> str:
        """De vertalingen zonder hun cursieve Sanskriettermen, om Engelse woorden te herkennen."""
        if not hasattr(self, "_english"):
            self._english = re.sub(r"\*[^*]*\*", " ", " ".join(t.get("en") or "" for t in self.translations.values())).lower()
        return self._english

    def _containing(self, word: str) -> set[int]:
        """Passages waar het woord letterlijk in staat, met de spellingen die een lezer ervoor gebruikt (yonivyapad, garbhasrava, krichchhra)."""
        plain = word
        for a, b in (("chchh", "cch"), ("sh", "s"), ("chh", "ch"), ("ee", "i"), ("oo", "u"), ("w", "v")):
            plain = plain.replace(a, b)
        simple = re.sub(r"(?<!c)ch", "c", plain)  # niet in "cch": gacchati
        tries = [[word]]
        if self._plain_english().count(word) < 3:  # "stops" is geen andere spelling van een Sanskrietwoord
            tries += [[plain], [simple], [simple.replace("ri", "r")], [simple[:-1]] if len(simple) > 6 else []]
        for forms in tries:
            forms = {f for w in forms for f in (w, w[:-1] + {"d": "t", "t": "d"}.get(w[-1], w[-1]))}
            hits = {r[0] for f in forms for r in self.con.execute(
                "SELECT rowid FROM chunks_fts WHERE chunks_fts MATCH ?", (f'"{f}"',))}
            if hits:
                return hits
        return set()

    def literal(self, query: str, works: list[str] | None = None, commentators: list[str] | None = None,
                first: list[str] | None = None, backend: str | None = None) -> list[dict]:
        """Passages met een zeldzaam Sanskrietwoord uit de vraag, hoogstens vier. In de gewone zoeklijsten verdrinkt zo'n woord tussen de rest
        van de vraag (phalinī, Su. Utt. 38.18). first: commentaren die voorgaan, omdat de vraag hun commentator noemt."""
        mask, found = self._mask(works, commentators), []
        words = [w for w in re.findall(r"[a-z]{5,}", fold(query)) if not re.search(NOT_A_TOPIC, w)]
        words += [fold(iast()[t]) for t in iast() if len(loose(t)) >= 6 and re.search(rf"\b{re.escape(fold(t))}\b", fold(query))]
        for w in dict.fromkeys(words):
            hits = self._containing(w) if w not in ENGLISH else set()
            if 0 < len(hits) <= RARE and (hits := [i for i in hits if mask[i]]):
                found.append(hits)
        if not found:
            return []
        backend = backend or self.backend
        qv = self._query_vec(query, backend)
        _, emb, emb_tr = self._space(backend)
        every = sorted({i for hits in found for i in hits})
        close = dict(zip(every, np.max([m[every] @ qv for m in (emb, emb_tr) if m is not None], axis=0)))
        ranked = [sorted(hits, key=lambda i: (self._commentators[i] in (first or []), close[i]), reverse=True)
                  for hits in sorted(found, key=len)]
        if len(ranked) == 1 and not first:  # een woord kan per werk iets anders betekenen: eerst de beste plaats van elk werk
            seen: dict[str, int] = {}
            turn = {i: seen.__setitem__(w := self._works[i], seen.get(w, 0) + 1) or seen[w] for i in ranked[0]}
            ranked[0].sort(key=turn.get)
        each = 4 if len(ranked) == 1 else 2
        rows = [i for hits in ranked for i in hits[:each]]
        if first:  # bij de uitleg van een commentator hoort het vers zelf
            verse = [i for i in ranked[0] if not self._commentators[i]]
            rows = rows[:2] + verse[:1] + rows[2:]
        rows = list(dict.fromkeys(rows))[:4]
        return [{**self._record(i), "confidence": None, "expansions": [], "feedback": None} for i in rows]

    def dense(self, query: str, limit: int, qv: np.ndarray | None = None, backend: str | None = None,
              mask: np.ndarray | None = None) -> list[list[tuple[int, float]]]:
        """Ranked lists per embedding space: IAST and (if built) translations."""
        backend = backend or self.backend
        _, emb, emb_tr = self._space(backend)
        if qv is None:
            qv = self._query_vec(query, backend)

        def top_list(matrix: np.ndarray) -> list[tuple[int, float]]:
            sims = similarity(matrix, qv)
            if mask is not None:
                sims = np.where(mask, sims, -np.inf)
            top = np.argpartition(-sims, min(limit, len(sims) - 1))[:limit]
            top = top[np.argsort(-sims[top])]
            return [(int(i), float(sims[i])) for i in top if np.isfinite(sims[i])]

        return [top_list(m) for m in (emb, emb_tr) if m is not None]

    def query_vec(self, query: str, backend: str | None = None) -> np.ndarray:
        return self._query_vec(query, backend or self.backend)

    @lru_cache(maxsize=256)  # één vraag wordt per werk opnieuw gezocht  # noqa: B019: er is maar één Searcher
    def _query_vec(self, query: str, backend: str) -> np.ndarray:
        if backend == "openai":
            from .openrouter import embed
            vecs, _ = embed([query], self._space(backend)[0])
            qv = np.asarray(vecs[0], dtype=np.float32)
            qv /= np.linalg.norm(qv)
        else:
            qv = self._embedder.encode([f"query: {query}"], normalize_embeddings=True)[0].astype(np.float32)
        return qv

    # -- relevance feedback (👍/👎 van de onderzoeker) -------------------------
    def cached_vecs(self, texts: list[str], backend: str) -> dict[str, list[float]]:
        """Vectoren van eerdere vragen en notities; elke tekst wordt maar één keer berekend."""
        # cache per embeddingmodel: vectoren van verschillende backends zijn onvergelijkbaar
        all_caches = load_query_vecs()
        model_name = self._space(backend)[0]
        model_key = f"{backend}:{model_name}"
        if all_caches and not all(isinstance(v, dict) for v in all_caches.values()):
            all_caches = {}  # oud, plat formaat zonder modelsleutel: opnieuw opbouwen
        cache = all_caches.setdefault(model_key, {})
        missing = sorted(set(texts) - set(cache))
        if missing:
            if backend == "openai":
                from .openrouter import embed
                vecs, _ = embed(missing, model_name)
            else:
                vecs = self._embedder.encode([f"query: {t}" for t in missing],
                                             normalize_embeddings=True)
            for t, v in zip(missing, vecs):
                v = np.asarray(v, dtype=np.float32)
                cache[t] = (v / np.linalg.norm(v)).tolist()
            save_query_vecs(all_caches)
        return cache

    def _feedback_for(self, qv: np.ndarray, backend: str) -> dict[str, bool]:
        """Laatste oordeel per chunk-id uit eerdere, voldoende gelijkende vragen."""
        entries = load_feedback()
        if not entries:
            return {}
        cache = self.cached_vecs([e["query"] for e in entries if e.get("query")], backend)
        threshold = FEEDBACK_SIM.get(backend, 0.75)
        out: dict[str, bool] = {}
        for e in entries:  # chronologisch: het laatste oordeel wint
            t = e.get("query")
            if t in cache and float(np.asarray(cache[t], dtype=np.float32) @ qv) >= threshold:
                cid = e["id"] if e.get("corpus") == "etexts" else self.from_sarit.get(e["id"], e["id"])
                out[cid] = bool(e["relevant"])
        return out

    # -- fusion + rerank -----------------------------------------------------
    def search(self, query: str, k: int = 8, pool: int = 50,
               works: list[str] | None = None, commentators: list[str] | None = None, backend: str | None = None, on_step=None,
               terms: list[str] | None = None, wording: str = "", rerank: bool = True) -> list[dict]:
        """works: sleutels uit works.WORKS, None = alle. commentators: welke commentaren meedoen, None = alle, [] = geen.
        terms, wording: zoekhulp uit hints.py. rerank=False: enkel de zoeklijsten samen."""
        backend = backend or self.backend
        expansions = self.expand_query(query)
        qv = self._query_vec(query, backend)
        mask = self._mask(works, commentators)
        dense = self.dense(query, pool, qv=qv, backend=backend, mask=mask)
        ranked_lists = [self.bm25(query, expansions, pool, mask)] + dense
        if terms:
            ranked_lists.append(self.bm25("", [fold(t) for t in terms], pool, mask))
        extra = self.dense(wording, pool, backend=backend, mask=mask) if wording else []
        ranked_lists += extra
        rrf: dict[int, float] = {}
        for lst in ranked_lists:
            for rank, (rowid, _) in enumerate(lst):
                rrf[rowid] = rrf.get(rowid, 0.0) + 1.0 / (RRF_K + rank + 1)

        fb = self._feedback_for(qv, backend)
        for cid, rel in fb.items():
            row = self.con.execute("SELECT rowid FROM chunks WHERE id=?", (cid,)).fetchone()
            if not row or mask is not None and not mask[row[0]]:
                continue
            if rel:  # 👍: gegarandeerd in de kandidatenpool
                rrf[row[0]] = rrf.get(row[0], 0.0) + FEEDBACK_BOOST
            elif row[0] in rrf:  # 👎: demotie
                rrf[row[0]] -= FEEDBACK_BOOST
        candidates = sorted(rrf, key=rrf.get, reverse=True)

        use_reranker = self.use_reranker and rerank
        recs = [self._record(r) for r in candidates[:max(k * 3, 24)]]
        recs = recs[:max(k * 3, 24)] if use_reranker else recs[:k]

        if use_reranker and recs:
            if on_step:
                on_step("rank")
            # rerank against the translation when available (cross-lingual
            # IAST pairs get meaningless scores)
            pairs = [(query, r.get("en") or r.get("nl") or r["text_iast"]) for r in recs]
            scores = self._reranker.predict(pairs, batch_size=8)  # 8 is op een laptop dubbel zo snel als 32
            conf = 1.0 / (1.0 + np.exp(-np.asarray(scores, dtype=np.float64)))
            for r, c in zip(recs, conf):
                r["confidence"] = round(float(c), 3)
            # 👍/👎 als zachte correctie op de confidence, geen harde voorrang:
            # een 👍-passage met lage confidence belandt niet meer automatisch op #1
            def sort_key(r: dict) -> float:
                judged = fb.get(r["id"])
                bonus = (FEEDBACK_SORT_BONUS if judged is True
                         else -FEEDBACK_SORT_PENALTY if judged is False else 0.0)
                return r["confidence"] + bonus
            recs.sort(key=sort_key, reverse=True)
            if len(dense) == 2:
                # de rangschikker laat soms het juiste vers vallen: de plaats in de Engelse zoeklijst telt even zwaar mee
                # (gemeten op 20 vragen, scripts/eval_ranking.py)
                en = {rowid: i for i, (rowid, _) in enumerate(dense[1])}
                for i, (rowid, _) in enumerate(extra[1] if extra else []):
                    en[rowid] = min(i, en.get(rowid, 99))
                place = {r["id"]: 1 / (10 + i) + 1 / (10 + en.get(r["rowid"], 99)) + {True: 0.03, False: -0.2}.get(fb.get(r["id"]), 0.0)
                         for i, r in enumerate(recs)}
                recs.sort(key=lambda r: place[r["id"]], reverse=True)
        else:
            for r in recs:
                r["confidence"] = round(rrf[r["rowid"]] / (2.0 / (RRF_K + 1)), 3)
        for r in recs:
            r["expansions"] = expansions
            r["feedback"] = fb.get(r["id"])
        return recs[:k]

    def _record(self, rowid: int) -> dict:
        row = self.con.execute(
            f"SELECT {', '.join(COLUMNS)} FROM chunks WHERE rowid=?", (rowid,)).fetchone()
        rec = dict(zip(COLUMNS, row))
        rec["poem"] = bool(rec["poem"])
        rec["is_commentary"] = bool(rec["is_commentary"])
        for f in ("variant_notes", "commentator_intro", "inserted_from"):
            if rec[f]:
                rec[f] = json.loads(rec[f])
        tr = self.translations.get(rec["id"], {})
        rec["en"], rec["check"] = tr.get("en"), tr.get("check") or []
        # bronkoppelingen: PDF-pagina (2018 e-edities) en eSushruta-webpagina
        work = rec["work"]
        key = self.to_sarit.get(rec["id"], ".").split(".", 1)[1]
        page = self.page_maps.get(work, {}).get(key)
        if page:
            # unieke query per doelpagina: voorkomt dat de browser-viewer de
            # onthouden leespositie boven het #page-anker verkiest
            rec["pdf_link"] = f"/public/editions/{work}_2018.pdf?p={page}#page={page}"
            rec["pdf_page"] = page
        if work == "sushruta":
            url = self.esushruta_urls.get(f"{rec['section_n']}.{rec['chapter_n']}")
            if url:
                rec["web_link"] = url
        return apply_to_record(rec, self.corrections)
