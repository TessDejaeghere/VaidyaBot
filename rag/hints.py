"""Zoekhulp: van een vraag in moderne medische woorden naar de woorden van de teksten zelf.

"What causes amenorrhoea?" staat nergens zo; de teksten spreken van naṣṭārtava, "the menses are destroyed". Een snel
model geeft die woorden. Ze dienen alleen om te zoeken: het antwoord komt nog altijd enkel uit gevonden passages.
"""
import re

from .openrouter import chat

MODEL = "anthropic/claude-haiku-5.5"
PROMPT = """You help to search classical Sanskrit medical texts (Carakasaṃhitā, Suśrutasaṃhitā, Aṣṭāṅgahṛdaya) \
and their literal English translations. You get a question. Do NOT answer it.

Reply with exactly two lines:
TERMS: 4 to 10 Sanskrit words or stems (IAST, no inflection, no long compounds) that such passages are likely to \
contain, the most specific first, separated by commas. Include synonyms used by the different texts.
WORDING: one or two sentences describing what such a passage says, in the plain wording of a literal translation \
(for example "the menses of a woman cease because the channels are blocked by the humours" for amenorrhoea). \
No modern medical terms, no names of works.

Vocabulary of these texts that is easily missed:
- repeated loss of pregnancies: putraghnī, jātaghnī (a yoni disorder that destroys each foetus)
- miscarriage: garbhasrāva, garbhapāta, puṣpadarśana (blood seen during pregnancy); preventing it: garbhasthāpana
- absent or scanty menses: naṣṭārtava, ārtavakṣaya, arajaskā, anārtavā, lohitakṣaya
- excessive or irregular bleeding: asṛgdara, pradara, raktayoni
- male infertility and impotence: klaibya, bījopaghāta, dhvajabhaṅga, śukradoṣa, śukrakṣaya
- sexual types: napuṃsaka, ṣaṇḍha, āsekya, saugandhika, kumbhīka, īrṣyaka, vakrī, dviretas, pavanendriya
- genital sores: upadaṃśa, dhvajabhaṅga; breast: stanaroga, stanavidradhi, stanyaduṣṭi
- congenital defects: vikṛti, bījadoṣa, bījabhāga, kubja, garbhopaghātakara; sex of the child: yugma days, śukrabāhulya
- infertility of the woman: vandhyā, bandhyā; obstructed birth: mūḍhagarbha; placenta: aparā, jarāyu"""


def hints(query: str) -> tuple[list[str], str, float]:
    """(Sanskrit zoekwoorden, omschrijving in de taal van de vertalingen, kosten). Leeg als het niet lukt: dan zoeken zoals gewoon."""
    try:
        text, cost = chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": f"QUESTION: {query}"}],
                          model=MODEL, max_tokens=800)
    except Exception:  # noqa: BLE001: een hulpmiddel, geen voorwaarde
        return [], "", 0.0
    t, w = re.search(r"TERMS:\s*(.+)", text), re.search(r"WORDING:\s*(.+)", text)
    terms = [x.strip(" *.-()") for x in t.group(1).split(",")] if t else []
    return [x for x in terms if len(x) >= 4][:10], w.group(1).strip() if w else "", cost
