import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

// Notities van de onderzoeker: een gemiste passage, een bijsturing, of het overzicht van alles wat bewaard is.
// Keuzes die de server terugstuurt staan in props: Chainlit bouwt een paneel in het gesprek soms opnieuw op.
const kop = { color: "#6D2B22" };
const serif = { fontFamily: "Cambria, Georgia, serif" };
const kiezer = { border: "1px solid #C9A227", borderRadius: 6, padding: "6px 8px", background: "transparent", maxWidth: "100%" };

export default function NotitiePaneel() {
  const ref = props.ref_ || {};
  const secties = props.sections || [];
  const [work, setWork] = useState(ref.work || (secties[0] || {}).work);
  const [section, setSection] = useState(ref.section || 1);
  const [chapter, setChapter] = useState(ref.chapter || "");
  const [verse, setVerse] = useState(ref.verse || "");
  const [text, setText] = useState("");
  const [always, setAlways] = useState(false);
  const [edit, setEdit] = useState(null); // id van de notitie die open staat
  const [busy, setBusy] = useState(false);
  const kaderRef = useRef(null);
  useEffect(() => { kaderRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, []); // een nieuw paneel komt meteen in beeld

  const stuur = async (name, payload) => {
    if (busy) return;
    setBusy(true);
    try {
      await callAction({ name, payload: { panel: props.panel, ...payload } });
    } finally {
      setBusy(false);
    }
  };

  const vraag = props.question && <p className="text-sm mb-2">Your question: <em>{props.question}</em></p>;
  const kader = (inhoud) => <div ref={kaderRef} className="p-3 rounded-md text-sm" style={{ border: "1px solid #C9A227", maxWidth: 680 }}>{inhoud}</div>;

  if (props.done) {
    return kader(<>
      <p>✓ {props.done}</p>
      {props.question && !props.asked && <Button size="sm" className="mt-2" disabled={busy} onClick={() => stuur("ask_again", { question: props.question })}>🔄 Answer the question again</Button>}
    </>);
  }

  if (props.mode === "passage") {
    const hier = secties.filter((s) => s.work === work);
    const max = (hier.find((s) => s.n === Number(section)) || {}).chapters;
    const klaar = Number(chapter) > 0 && Number(verse) > 0;
    const zoek = () => klaar && stuur("note_lookup", { work, section: Number(section), chapter: Number(chapter), verse: Number(verse) });
    return kader(<>
      <h3 className="font-bold mb-1" style={kop}>Add a passage that was missed</h3>
      {vraag}
      <p className="mb-2">Which verse belongs with this question? It will then always be used for questions like this one.</p>
      <div className="flex flex-wrap gap-2 items-center mb-2">
        <select aria-label="Work" style={kiezer} value={work} onChange={(e) => { setWork(e.target.value); setSection(1); }}>
          {[...new Map(secties.map((s) => [s.work, s.title])).entries()].map(([k, t]) => <option key={k} value={k}>{t}</option>)}
        </select>
        <select aria-label="Section" style={kiezer} value={section} onChange={(e) => setSection(Number(e.target.value))}>
          {hier.map((s) => <option key={s.n} value={s.n}>{s.name}</option>)}
        </select>
        <Input aria-label="Chapter" type="number" min="1" max={max} placeholder={`chapter (1–${max})`} style={{ width: 140 }} value={chapter} onChange={(e) => setChapter(e.target.value)} />
        <Input aria-label="Verse" type="number" min="1" placeholder="verse" style={{ width: 90 }} value={verse}
          onChange={(e) => setVerse(e.target.value)} onKeyDown={(e) => e.key === "Enter" && zoek()} />
        <Button size="sm" variant="outline" disabled={busy || !klaar} onClick={zoek}>Look up</Button>
      </div>
      {props.error && <p style={{ color: "#8a6d1a" }}>{props.error}</p>}
      {(props.found || []).map((f) => (
        <div key={f.id} className="mb-2 pl-3" style={{ borderLeft: "2px solid #C9A227", paddingLeft: "0.75rem" }}>
          <p className="font-semibold">{f.ref}</p>
          <p style={serif}>{f.sanskrit}</p>
          <p style={serif}>{f.translation}</p>
        </div>
      ))}
      {(props.found || []).length > 0 && <Button size="sm" disabled={busy} onClick={() => stuur("note_save", { kind: "passage", question: props.question, passages: props.found.map((f) => f.id) })}>Save this passage</Button>}
    </>);
  }

  if (props.mode === "remark") {
    return kader(<>
      <h3 className="font-bold mb-1" style={kop}>Adjust the answers</h3>
      {vraag}
      <p className="mb-2">What should VaidyaBot do differently, or know? One subject per note works best.</p>
      <Textarea rows={4} maxLength={600} value={text} onChange={(e) => setText(e.target.value)} placeholder="For example: in these texts ṛtu also means the days on which conception is possible, not only the menses." />
      <div className="my-2">
        <label className="block"><input type="radio" checked={!always} onChange={() => setAlways(false)} /> Only for questions about this subject</label>
        <label className="block"><input type="radio" checked={always} onChange={() => setAlways(true)} /> For every question (general rule)</label>
      </div>
      {props.error && <p style={{ color: "#8a6d1a" }}>{props.error}</p>}
      <Button size="sm" disabled={busy || !text.trim()} onClick={() => stuur("note_save", { kind: always ? "rule" : "remark", question: props.question, text })}>Save</Button>
    </>);
  }

  const SOORT = { rule: "For every question", remark: "About a subject", passage: "Passages that belong with a question" };
  const notes = props.notes || [];
  return kader(<>
    <h3 className="font-bold mb-1" style={kop}>My notes</h3>
    {notes.length === 0 && <p>You have no notes yet. Below each answer you can add a passage that was missed, or adjust the answer.</p>}
    {Object.entries(SOORT).map(([soort, titel]) => notes.some((n) => n.kind === soort) && (
      <div key={soort} className="mt-3">
        <p className="font-semibold" style={kop}>{titel}</p>
        {notes.filter((n) => n.kind === soort).map((n) => (
          <div key={n.note_id} className="mt-2" style={{ borderLeft: "2px solid #C9A227", paddingLeft: "0.75rem" }}>
            {edit === n.note_id ? (
              <>
                <Textarea rows={3} maxLength={600} value={text} onChange={(e) => setText(e.target.value)} />
                <Button size="sm" className="mt-1" disabled={busy || !text.trim()} onClick={() => { setEdit(null); stuur("note_edit", { id: n.note_id, text }); }}>Save</Button>
              </>
            ) : <p>{n.kind === "passage" ? n.refs : n.text}</p>}
            {n.question && n.kind !== "rule" && <p className="text-xs italic opacity-80">With the question: {n.question}</p>}
            <div className="flex gap-1">
              {n.kind !== "passage" && edit !== n.note_id && <Button variant="ghost" size="sm" onClick={() => { setEdit(n.note_id); setText(n.text); }}>✏️ edit</Button>}
              <Button variant="ghost" size="sm" disabled={busy} onClick={() => stuur("note_delete", { id: n.note_id })}>🗑 delete</Button>
            </div>
          </div>
        ))}
      </div>
    ))}
  </>);
}
