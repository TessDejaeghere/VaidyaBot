"""Word-rapport van een antwoord (Engels): gestructureerd, met versverwijzingen per bron."""
import re
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt, RGBColor

from .articles import reference
from .answer import citation, origin_note, kind, translation

MAROON = RGBColor(0x6D, 0x2B, 0x22)


def _add_markdown(doc: Document, text: str) -> None:
    """Minimal markdown → docx: koppen, bullets, vet; [#n]-verwijzingen blijven staan."""
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            doc.add_heading(m.group(2).strip(), level=min(len(m.group(1)) + 1, 4))
            continue
        bullet = re.match(r"^\s*[-*]\s+(.*)", line)
        p = doc.add_paragraph(style="List Bullet" if bullet else None)
        content = bullet.group(1) if bullet else line
        # vet (**...**) inline verwerken
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*", content)):
            run = p.add_run(part)
            run.bold = i % 2 == 1


def build_report(path: Path, query: str, answer_text: str, sources: list[dict],
                 model_label: str, reading: list[dict] | None = None, scholars: dict | None = None) -> Path:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Cambria"
    style.font.size = Pt(11)

    doc.add_heading("VaidyaBot — research report", level=0)
    meta = doc.add_paragraph()
    meta.add_run("Question: ").bold = True
    meta.add_run(query)
    meta.add_run(f"\nDate: {datetime.now():%d %B %Y, %H:%M}   ·   Model: {model_label}"
                 "\nThe answer is meant to rest only on the passages listed; "
                 "[#n] refers to the list of sources below.").italic = True

    doc.add_heading("Answer", level=1)
    _add_markdown(doc, answer_text)

    if scholars:
        doc.add_heading("What scholars say", level=1)
        doc.add_paragraph().add_run("From the researcher's own articles. These are modern interpretations, not the Sanskrit texts.").italic = True
        _add_markdown(doc, scholars["text"])
        for i, r in enumerate(scholars["used"], 1):
            doc.add_paragraph(f"[A{i}] {reference(r)}")

    doc.add_heading("Sources", level=1)
    for i, r in enumerate(sources, 1):
        h = doc.add_heading(f"[#{i}] {citation(r)} ({kind(r)})", level=2)
        for run in h.runs:
            run.font.color.rgb = MAROON
        info = doc.add_paragraph()
        info.add_run(
            f"Cited in the answer: {'yes' if r.get('cited') else 'no'}"
            + (f"   ·   {c}" if (c := origin_note(r)) else "")
            + (f"   ·   edition PDF p. {r['pdf_page']}" if r.get("pdf_page") else "")).italic = True
        p = doc.add_paragraph()
        p.add_run("Sanskrit (IAST): ").bold = True
        p.add_run(r["text_iast"])
        text, lang = translation(r)
        if text:
            p = doc.add_paragraph()
            p.add_run("Proposed translation: " if lang == "en" else "Proposed translation (Dutch): ").bold = True
            p.add_run(text)
        if r.get("variant_notes"):
            p = doc.add_paragraph()
            p.add_run("Variants (ed.): ").bold = True
            p.add_run("; ".join(r["variant_notes"]))
        e = doc.add_paragraph()
        e.add_run(f"Edition: {r['edition']}").italic = True

    if reading:
        doc.add_heading("Further reading", level=1)
        doc.add_paragraph().add_run("Titles from the bibliography of Dominik Wujastyk. VaidyaBot has not read these works.").italic = True
        for r in reading:
            doc.add_paragraph(r["citation"] + (f" {r['url']}" if r["url"] and r["url"] not in r["citation"] else ""), style="List Bullet")

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path
