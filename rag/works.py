"""De werken (eTexts) en hun commentatoren. De sleutels zijn het eerste deel van elk passage-id."""
import re
import unicodedata

WORKS = {
    "caraka": "Carakasaṃhitā",
    "sushruta": "Suśrutasaṃhitā",
    "astangahrdaya": "Aṣṭāṅgahṛdaya",
    "madhavanidana": "Mādhavanidāna",
    "sarngadhara": "Śārṅgadharasaṃhitā",
}
BRHATTRAYI = ["caraka", "sushruta", "astangahrdaya"]

# sleutel: (commentator, titel, werk)
COMMENTATORS = {
    "ayurvedadipika": ("Cakrapāṇidatta", "Āyurvedadīpikā", "caraka"),
    "nibandhasangraha": ("Ḍalhaṇa", "Nibandhasaṅgraha", "sushruta"),
    "nyayacandrika": ("Gayadāsa", "Nyāyacandrikā", "sushruta"),
    "sarvangasundara": ("Aruṇadatta", "Sarvāṅgasundarā", "astangahrdaya"),
    "ayurvedarasayana": ("Hemādri", "Āyurvedarasāyana", "astangahrdaya"),
    "madhukosa": ("Vijayarakṣita / Śrīkaṇṭhadatta", "Madhukośa", "madhavanidana"),
    "atankadarpana": ("Vācaspati", "Ātaṅkadarpaṇa", "madhavanidana"),
    "dipika": ("Āḍhamalla", "Dīpikā", "sarngadhara"),
    "gudharthadipika": ("Kāśīrāma", "Gūḍhārthadīpikā", "sarngadhara"),
}

# namen in een vraag (zonder diakritische tekens) -> werk
NAMES = {
    "caraka": r"\b(?:caraka|charaka)", "sushruta": r"\bsus?h?ruta", "madhavanidana": r"\bmadhava",
    "astangahrdaya": r"\b(?:vagbhata|ash?tang)", "sarngadhara": r"\bsh?arngadhara",
}
COMMENTATOR_IN_QUESTION = {
    "ayurvedadipika": r"ch?akrapani|ayurvedadipika", "nibandhasangraha": r"dallh?ana?\b|dalhan|nibandhasa[nm]graha", "nyayacandrika": r"gayadasa|nyayach?andrika",
    "sarvangasundara": r"arunadatta|sarvangasundar", "ayurvedarasayana": r"hemadri|ayurvedarasayana",
    "madhukosa": r"vijayaraks[h]?ita|s[h]?rikant[h]?adatta|madhukos[h]?a", "atankadarpana": r"vach?aspati|atankadarpana",
    "dipika": r"adhamalla", "gudharthadipika": r"kas[h]?irama|gudh?arthadipika",
}
COMMENTATOR_NAMES = r"\b(?:" + "|".join(COMMENTATOR_IN_QUESTION.values()) + "|comment)"
# zoals Jan ze schrijft; hoofdletters tellen
ABBREVIATIONS = {"caraka": r"\bCS\b", "sushruta": r"\bSS\b", "astangahrdaya": r"\bAHS?\b"}


SHORT = {"caraka": "Caraka", "sushruta": "Suśruta", "astangahrdaya": "Aṣṭāṅgahṛdaya", "madhavanidana": "Mādhava", "sarngadhara": "Śārṅgadhara"}


def short_name(work: str, commentator: str | None) -> str:
    return f"{name_of(commentator)} on {SHORT[work]}" if commentator else SHORT[work]


def name_of(key: str) -> str:
    return COMMENTATORS[key][0] if key in COMMENTATORS else "unknown commentator"


def _plain(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))


def named_commentators(question: str) -> list[str]:
    """De commentaren waar een vraag naar vraagt: bij naam, of allemaal als ze "the commentators" of "the commentaries" noemt."""
    q = _plain(question).lower()
    named = [key for key, name in COMMENTATOR_IN_QUESTION.items() if re.search(rf"\b(?:{name})", q)]
    return named or (list(COMMENTATORS) if re.search(r"\bcomment(?:ator|ar)", q) else [])


def commentator_label(key: str) -> str:
    who, _, work = COMMENTATORS[key]
    plain = f" ({_plain(who)})" if _plain(who) != who else ""  # zo vindt de keuzelijst hem ook zonder diakritische tekens
    return f"{who}{plain} — on the {WORKS[work]}"
