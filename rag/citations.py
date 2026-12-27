"""Verwijzingen naar verzen in een onderzoeksartikel herkennen en aan onze verzen koppelen.

Herkent onder meer "Su:Sūtrasthāna 21.3–4", "Carakasaṃhitā, Cikitsāsthāna 15,65", "Ca.Sū.1.57", "CS 4.8.24" en, in naslagwerken met het deel van
de tekst in de kop van de bladzijde, "(13.18)". Scans zonder diakritische tekens mogen ("Siitrasthana"). Elke koppeling zegt hoe zeker ze is:
  quote  het artikel citeert het Sanskriet erbij, en dat staat in ons vers (ook als een andere editie anders nummert)
  exact  werk, deel en nummer staan er, en het vers bestaat bij ons
  check  het werk of het deel is afgeleid uit wat ervoor staat
Verwijzingen naar werken die we niet hebben (Aṣṭāṅgasaṅgraha, Bhela …) en naar verzen die niet bestaan vallen weg.
"""
import bisect
import re
import unicodedata

PARTS = {  # begin van de naam van een deel, zonder diakritische tekens -> section_n
    "caraka": {"sutra": 1, "nidana": 2, "vimana": 3, "sarira": 4, "indriya": 5, "cikitsa": 6, "kalpa": 7, "siddhi": 8},
    "sushruta": {"sutra": 1, "nidana": 2, "sarira": 3, "cikitsa": 4, "kalpa": 5, "uttara": 6},
    "astangahrdaya": {"sutra": 1, "sarira": 2, "nidana": 3, "cikitsa": 4, "kalpa": 5, "siddhi": 5, "uttara": 6},
    "madhavanidana": {"": 1},
    "sarngadhara": {"purva": 1, "madhyama": 2, "uttara": 3},
}
OTHER = "other"  # herkend, maar niet in VaidyaBot
WORK = re.compile("|".join(f"(?P<{k}>{v})" for k, v in {
    "caraka": r"[Cc]h?araka(?:[- ]*[Ss][a-z]{0,2}[- ]*hita)?|\bCS\b|\bCa(?=[.:, ])",
    "other": r"[Aa][sṣ]h?t[a-z]{1,3}g[a-z]{0,2}[- ]?[Ss][a-z]{1,3}graha|\bA\. ?[Ss](?=[. ])|\bAS\b|\b(?:Bhela|Harita|Kasyapa|Atharva|Mah[a]bh[a]rata|Rgveda)[a-z]*",
    "astangahrdaya": r"[Aa][sṣ]h?t[a-z]{1,3}g[a-z]{0,2}[- ]?[Hh]r[a-z]*|\bA\. ?[Hh](?=[. ])|\bAHr?S?\b",
    "sushruta": r"[Ss]u-? ?[sS]h?ruta(?:[- ]*[Ss][a-z]{0,2}[- ]*hita)?|\bSS\b|\bSu(?=:|\. ?[A-Z]|, [A-Z]| S[uū])",
    "madhavanidana": r"[Mm][a-z]?dh?ava-?nid[a-z]na",
    "sarngadhara": r"[Ss]h?[a-z]rngadhara[a-z]*",
}.items()))
NUM = r"[\dlI]{1,3}"
VERSE = rf"(?P<c>{NUM})(?P<sep> ?[.,:] ?)(?P<v>{NUM})(?![\d])(?:\(\d+\))?[a-f]{{0,2}}(?: ?[-–] ?(?P<e>\d{{1,3}})(?!\d|[.,:]\d)[a-f]{{0,2}})?"
PART = re.compile(r"(?P<part>\b[A-Za-z]{0,13}?(?:sth?[aou]na[mn]?|tantra[m]?|khanda[m]?)|\b(?:Su|Sut|Sutra|Ni|Nid|Vi|Vim|Sa|Sar|In|Ind|Ci|Cik|Ka|Kal|Si|Sid|U|Ut|Utt)\.?)\s*[(:,]?\s*" + VERSE)
DIRECT = re.compile(r"\s*[,:]?\s*(?P<s>[1-8])\.(?P<c>\d{1,3})\.(?P<v>\d{1,3})(?!\d)(?:\s?[-–]\s?(?P<e>\d{1,3})(?![\d.]))?")
PLAIN = re.compile(r"\s*,?\s*" + VERSE)  # Mādhavanidāna heeft geen delen
MORE = re.compile(r"\s*[;,]\s*(?P<c>\d{1,3})\.(?P<v>\d{1,3})(?![\d.])(?:[a-f]{0,2})(?:\s?[-–]\s?(?P<e>\d{1,3})(?![\d.]))?")
BARE = re.compile(r"[(;,]\s?(?P<c>\d{1,2})\. ?(?P<v>\d{1,3})(?![\d.])[a-f]{0,2}(?: ?[-–] ?(?P<e>\d{1,3})(?![\d.])[a-f]{0,2})?\s?(?=[);,])")
FULL = re.compile(r"\b[A-Za-z]{1,13}?(?:sth[ao]na|tantra|khanda)\b")
HEAD = 70  # tekens aan het begin van een bladzijde die een kop kunnen zijn
MIN_BARE = 20
HALF, QUOTED, NEARBY = 0.35, 0.6, 300  # HALF: vaak staat er maar een half vers
STOP = {"the", "of", "and", "is", "in", "to", "that", "as", "are", "by", "with", "for", "this", "which", "der", "die", "und", "le", "la", "les", "des", "et"}


def plain(s: str) -> str:
    """Zonder diakritische tekens, maar even lang, zodat plaatsen blijven kloppen."""
    return "".join(unicodedata.normalize("NFD", c)[0] for c in s)


def _letters(s: str) -> str:
    return re.sub(r"[^a-z]", "", re.sub(r"[ṃṅñṇ]", "n", s.lower()) if s.isascii() else plain(re.sub(r"[ṃṅñṇ]", "n", unicodedata.normalize("NFC", s.lower()))))


def _grams(s: str) -> set[str]:
    s = _letters(s).replace("m", "n")
    return {s[i:i + 5] for i in range(len(s) - 4)}


def _int(s: str) -> int:
    return int(s.replace("l", "1").replace("I", "1"))


def part_name(word: str) -> str | None:
    """"Siitrasthana", "Sū." … -> sutra. Scans verwisselen vooral de letters in het midden."""
    w = re.sub(r"(?:sth?[aou]na[mn]?|tantram?|khandam?)$|\.$", "", word.lower())
    for start, name in (("kalpasid", "kalpa"), ("nid", "nidana"), ("ni", "nidana"), ("vim", "vimana"), ("vi", "vimana"), ("in", "indriya"), ("c", "cikitsa"),
                        ("ka", "kalpa"), ("sid", "siddhi"), ("sa", "sarira"), ("ar", "sarira"), ("u", "uttara"), ("pu", "purva"), ("mad", "madhyama")):
        if w.startswith(start):
            return name
    if w == "si":
        return "siddhi"
    return "sutra" if re.match(r"s[a-z]{0,4}(?:tra?)?$", w) else None


class Verses:
    """Opzoeken in de grondteksten; con = de databank van de zoekindex."""

    def __init__(self, con):
        self.at: dict[tuple, list[tuple[int, int, str]]] = {}
        self.text: dict[str, str] = {}
        self._g: dict[str, set[str]] = {}
        for i, w, s, c, a, b, t in con.execute("SELECT id, work, section_n, chapter_n, first, last, text_iast FROM chunks WHERE is_commentary=0 AND first IS NOT NULL ORDER BY rowid"):
            self.at.setdefault((w, s, c), []).append((a, b or a, i))
            self.text[i] = t
        self.chapters: dict[tuple, list[int]] = {}
        for w, s, c in self.at:
            self.chapters.setdefault((w, s), []).append(c)

    def find(self, work: str, section: int, chapter: int, first: int, last: int) -> list[str]:
        return [i for a, b, i in self.at.get((work, section, chapter), []) if a <= last and b >= first][:15]

    def grams(self, i: str) -> set[str]:
        if i not in self._g:
            self._g[i] = _grams(self.text[i])
        return self._g[i]

    def quoted(self, near: list[str], work: str, section: int, chapter: int, cited: list[str]) -> str | None:
        """Het vers waarvan het Sanskriet bij de verwijzing staat: eerst het genoemde vers, dan het hoofdstuk, dan het hele deel."""
        near = [near[0], re.split(r"\d|[“\"]", near[0].lstrip(" :.,;|)]"))[0], *near[1:]]  # ook enkel het citaat, zonder de vertaling erna
        pieces = [g for t in near if len(g := _grams(t)) >= 20]
        if not pieces:
            return None

        def score(i: str) -> float:
            v = self.grams(i)
            return max(len(v & g) / min(len(v), len(g)) for g in pieces) if len(v) >= 20 else 0.0
        if cited and score(best := max(cited, key=score)) >= HALF:
            return best
        rows = [i for _, _, i in self.at.get((work, section, chapter), [])]
        if rows and score(best := max(rows, key=score)) >= QUOTED:
            return best
        if not all(_foreign(t) for t in near[:1]):
            return None
        rows = [i for c in self.chapters.get((work, section), []) for _, _, i in self.at[work, section, c]]
        return best if rows and score(best := max(rows, key=score)) >= 0.7 else None


def _foreign(text: str) -> bool:
    """Geen lopende tekst in een moderne taal, dus waarschijnlijk een citaat."""
    words = re.findall(r"[a-z]+", plain(text[:160]).lower())
    return len(words) > 4 and sum(w in STOP for w in words) / len(words) < 0.08


def references(pages: list[str], title: str, verses: Verses) -> list[dict]:
    """[{"id", "page", "at", "cited", "how"}]; at = plaats in de tekst van die bladzijde."""
    flat = [plain(p) for p in pages]
    in_title = {m.lastgroup for m in WORK.finditer(plain(title))} - {OTHER}
    default = in_title.pop() if len(in_title) == 1 else None
    out, seen, heads, bare = [], set(), {}, []
    last_work, last_page = None, -9  # laatst genoemde werk, voor verwijzingen zonder werk
    head_work, head_part, head_page = None, None, -9

    def add(n: int, m: re.Match, work: str, part: str | None, sure: bool, section: int | None = None) -> None:
        section = section or PARTS.get(work, {}).get(part if part is not None else "")
        if not section:
            return
        chapter, first = _int(m["c"]), _int(m["v"])
        last = int(m["e"]) if m["e"] else first
        if last < first and m["e"]:  # "119–20" = 119–120
            last = int(str(first)[:-len(m["e"])] + m["e"]) if len(m["e"]) < len(str(first)) else first
        cited = verses.find(work, section, chapter, first, min(max(last, first), first + 30))
        text = pages[n]
        after = re.split(r"\s\d{1,3} [A-Z]", text[m.end():m.end() + NEARBY])[0]  # tot de volgende voetnoot
        quote = verses.quoted([after, text[max(0, m.start() - NEARBY):m.start()]], work, section, chapter, cited) if sure else None
        ids = cited or ([quote] if quote else [])
        if quote and quote not in cited:
            ids = [quote]
        for i in ids:
            key = (n, i)
            how = "quote" if i == quote else "exact" if sure else "check"
            if key in seen:
                continue
            seen.add(key)
            out.append({"id": i, "page": n + 1, "at": m.start(), "how": how, "cited": f"{chapter}.{first}" + (f"–{last}" if last > first else "")})

    for n, f in enumerate(flat):
        names = [(m.end(), m.lastgroup) for m in WORK.finditer(f)]
        ends = [e for e, _ in names]
        head = f[:HEAD]
        if h := next((m for m in WORK.finditer(head) if len(m[0]) > 4), None):
            if head_work != h.lastgroup:
                head_part = None
            head_work, head_page = h.lastgroup, n
        if h := FULL.search(head):
            head_part, head_page = part_name(h[0]), n
        if n - head_page <= 2 and head_work and head_part:
            heads[n] = (head_work, head_part)

        def work_before(pos: int) -> tuple[str | None, bool]:
            k = bisect.bisect_right(ends, pos) - 1
            if k >= 0:
                gap = f[ends[k]:pos]
                if len(gap) <= 60 and not re.search(r"\d|;|\. [A-Z]", gap):
                    return names[k][1], True
                return names[k][1], False
            return (last_work if n - last_page <= 2 else None), False

        used = []
        for m in PART.finditer(f):
            word = m["part"]
            full = bool(FULL.fullmatch(word)) or len(word) > 6
            part = part_name(word)
            work, close = work_before(m.start())
            if not full:
                gap = f[ends[bisect.bisect_right(ends, m.start()) - 1]:m.start()] if close else "xxxx"
                if len(gap.strip(" .,:")) > 0:
                    close = False
                if not close and (not word.endswith(".") or word in ("In.", "U.", "Si.", "Vi.") and not work):
                    continue
            if not work or (not close and default and work != OTHER):
                work = default or work
            if not work or work == OTHER or part is None:
                continue
            used.append(m.span())
            add(n, m, work, part, close)
            pos = m.end()
            while m["sep"].strip() == "." and (x := MORE.match(f, pos)):
                add(n, x, work, part, close)
                used.append(x.span())
                pos = x.end()
        for m in WORK.finditer(f):
            if m.lastgroup == OTHER:
                continue
            if x := DIRECT.match(f, m.end()):
                add(n, x, m.lastgroup, None, True, int(x["s"]))
                used.append(x.span())
            elif m.lastgroup == "madhavanidana" and (x := PLAIN.match(f, m.end())):
                add(n, x, m.lastgroup, "", True)
        if n in heads:
            work, part = heads[n]
            if work != OTHER and part in PARTS.get(work, {}):
                bare += [(n, m, work, part) for m in BARE.finditer(f) if not any(a < m.end() and m.start() < b for a, b in used)]
        if names:
            last_work, last_page = names[-1][1], n
    if len(bare) >= MIN_BARE:  # alleen in een werk dat zo verwijst; elders is (3.12) iets anders
        for n, m, work, part in bare:
            add(n, m, work, part, False)
    return out
