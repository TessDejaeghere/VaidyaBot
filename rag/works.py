"""De werken (eTexts) en hun commentatoren. De sleutels zijn het eerste deel van elk passage-id."""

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
COMMENTATOR_NAMES = r"\b(?:cakrapani|chakrapani|dalha[nṇ]a|dalhan|gayadasa|arunadatta|hemadri|vijayaraksita|srikanthadatta|vacaspati|adhamalla|kasirama|comment)"
# zoals Jan ze schrijft; hoofdletters tellen
ABBREVIATIONS = {"caraka": r"\bCS\b", "sushruta": r"\bSS\b", "astangahrdaya": r"\bAHS?\b"}


SHORT = {"caraka": "Caraka", "sushruta": "Suśruta", "astangahrdaya": "Aṣṭāṅgahṛdaya", "madhavanidana": "Mādhava", "sarngadhara": "Śārṅgadhara"}


def short_name(work: str, commentator: str | None) -> str:
    return f"{name_of(commentator)} on {SHORT[work]}" if commentator else SHORT[work]


def name_of(key: str) -> str:
    return COMMENTATORS[key][0] if key in COMMENTATORS else "unknown commentator"


def commentator_label(key: str) -> str:
    who, _, work = COMMENTATORS[key]
    return f"{who} — on the {WORKS[work]}"
