import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

// Eigen onderzoeksartikelen: toevoegen, gegevens verbeteren, openen en wissen. De lijst komt van de server (props).
export default function ArtikelPaneel() {
  const [edit, setEdit] = useState(null); // {id, author, year, title}
  const [weg, setWeg] = useState(null); // id dat op bevestiging wacht
  const [busy, setBusy] = useState(false);
  const kaderRef = useRef(null);
  useEffect(() => { kaderRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, []); // een nieuw paneel komt meteen in beeld
  const articles = props.articles || [];

  const stuur = async (name, payload = {}) => {
    if (busy) return;
    setBusy(true);
    try {
      await callAction({ name, payload: { panel: props.panel, ...payload } });
    } finally {
      setBusy(false);
    }
  };
  const voegToe = () => {
    stuur("article_add");
    // het uploadvak komt onderaan in het gesprek: breng het in beeld
    [600, 1500].forEach((ms) => setTimeout(() => document.getElementById("ask-button-input")?.parentElement?.scrollIntoView({ block: "center", behavior: "smooth" }), ms));
  };
  const veld = (k, label, breedte) => (
    <Input aria-label={label} placeholder={label} style={{ width: breedte, maxWidth: "100%" }} value={edit[k]} onChange={(e) => setEdit({ ...edit, [k]: e.target.value })} />
  );

  return (
    <div ref={kaderRef} className="p-3 rounded-md text-sm" style={{ border: "1px solid #C9A227", maxWidth: 680 }}>
      <h3 className="font-bold mb-1" style={{ color: "#6D2B22" }}>My articles</h3>
      <p className="mb-2">Add research articles as PDF. If they say something about your question, you get a separate part “What scholars say” below the answer, with author and page.</p>
      <Button size="sm" disabled={busy} onClick={voegToe}>➕ Add a PDF</Button>
      <p className="text-xs mt-2">The PDF stays on this computer. To make it searchable, its text is sent once to the online service (OpenRouter), and with a question the fitting fragments are sent along. Only add articles that you may use in this way.</p>
      {articles.length === 0 && <p className="mt-3">You have no articles yet.</p>}
      {articles.map((a) => (
        <div key={a.id} className="mt-3" style={{ borderLeft: "2px solid #C9A227", paddingLeft: "0.75rem" }}>
          {edit && edit.id === a.id ? (
            <div className="flex flex-wrap gap-2">
              {veld("author", "Author", 300)}{veld("year", "Year", 90)}{veld("title", "Title", 560)}
              <Button size="sm" disabled={busy || !edit.title.trim()} onClick={() => { const e = edit; setEdit(null); stuur("article_edit", e); }}>Save</Button>
              <Button variant="ghost" size="sm" onClick={() => setEdit(null)}>Cancel</Button>
            </div>
          ) : (
            <>
              <p><span className="font-semibold">{a.author || "Author unknown"}</span>{a.year ? ` (${a.year})` : ""}. {a.title}</p>
              <p className="text-xs opacity-80">{a.file}, {a.pages} pages</p>
              <div className="flex flex-wrap gap-1">
                <Button variant="ghost" size="sm" disabled={busy} onClick={() => stuur("open_article", { id: a.id, page: 1 })}>📄 open</Button>
                <Button variant="ghost" size="sm" onClick={() => setEdit({ id: a.id, author: a.author, year: a.year, title: a.title })}>✏️ edit</Button>
                {weg === a.id
                  ? <Button variant="ghost" size="sm" disabled={busy} style={{ color: "#8b1e1e" }} onClick={() => { setWeg(null); stuur("article_delete", { id: a.id }); }}>Delete this article from VaidyaBot?</Button>
                  : <Button variant="ghost" size="sm" onClick={() => setWeg(a.id)}>🗑 delete</Button>}
              </div>
            </>
          )}
        </div>
      ))}
    </div>
  );
}
