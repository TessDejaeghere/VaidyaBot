"""Vervolgvragen: "En wat zegt Suśruta daarover?" omzetten in een vraag die op zichzelf te zoeken is.

Elke beurt is {"question", "answer", "sources": [id, ...]}. Een snel model herschrijft de nieuwe vraag met behulp
van het gesprek en zegt welke passages van het vorige antwoord nodig blijven. Daarna loopt alles zoals bij een
gewone vraag: opnieuw zoeken in de teksten, en alleen antwoorden uit passages.
"""
import re

from . import local_llm
from .openrouter import chat

REWRITER = "anthropic/claude-haiku-5.5"
TURNS, MAX_KEEP = 3, 4

PROMPT = """You prepare search questions for a database of Sanskrit medical texts (Carakasaṃhitā, \
Suśrutasaṃhitā, Aṣṭāṅgahṛdaya, their commentaries, and others). You get a conversation and a new message. \
Do NOT answer the message.

Reply with exactly two lines:
QUESTION: the new message as one complete English question that can be understood without the conversation. \
Fill in what "it", "that", "there", "and Suśruta?" refer to, and keep Sanskrit terms. Keep it short: one question, no alternatives with "or", no list of works, nothing that was not asked. \
If the message is already complete or starts a new subject, repeat it unchanged.
KEEP: the numbers of the passages from the LAST answer that the new message asks about or builds on \
(for example 2, 5), or none. For a new subject: none."""


def _plain(text: str) -> str:
    return re.sub(r"\n+\*Note:.*", "", text, flags=re.S).strip()


def conversation(history: list[dict], chars: int, turns: int = TURNS, numbers: bool = False) -> str:
    """Eerdere vragen en antwoorden; verwijzingen vallen weg, want [#2] is nu een andere passage."""
    out = []
    for n, t in enumerate(history[-turns:], 1):
        text = _plain(t["answer"])
        if not (numbers and n == len(history[-turns:])):
            text = re.sub(r"\s*\[#[^\]]*\]", "", text)
        out.append(f"Researcher: {t['question']}\nAssistant: {text if len(text) <= chars else text[:chars] + ' […]'}")
    return "\n\n".join(out)


def rewrite(query: str, history: list[dict], local: bool = False) -> tuple[str, list[str], float]:
    """(zelfstandige vraag, id's van passages die nodig blijven, kosten)."""
    messages = [{"role": "system", "content": PROMPT},
                {"role": "user", "content": f"CONVERSATION:\n\n{conversation(history, 900 if local else 4000, 1 if local else TURNS, numbers=True)}"
                 f"\n\nNEW MESSAGE: {query}"}]
    text, cost = (local_llm.chat(messages, max_tokens=160), 0.0) if local else chat(messages, model=REWRITER, max_tokens=1000)
    m = re.search(r"QUESTION:\s*(.+)", text)
    question = m.group(1).strip().strip('"*') if m else f"{history[-1]['question']} {query}"
    k = re.search(r"KEEP:\s*(.+)", text)
    ids = history[-1]["sources"]
    # wat de onderzoeker zelf noemt ("passage 2", "#2") telt altijd mee
    named = re.findall(r"(?:#|\b(?:passage|source|bron|number|nr\.?)\s*#?)(\d+)", query, flags=re.I)
    keep = dict.fromkeys(int(n) for n in named + re.findall(r"\d+", k.group(1) if k else ""))
    return question, [ids[n - 1] for n in keep if 1 <= n <= len(ids)][:MAX_KEEP], cost
