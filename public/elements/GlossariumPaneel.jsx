import { useEffect, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

// Het glossarium in het zijpaneel: alle termen bekijken, zoeken, toevoegen, aanpassen en verwijderen.
const kop = { color: "#6D2B22" };
const LEEG = { id: "", term: "", variants: "", description: "" };
const plat = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/sh/g, "s").replace(/ch/g, "c").replace(/ri/g, "r").replace(/[^a-z0-9]+/g, " ");
const los = (s) => plat(s).replace(/ /g, "");
const MERK = { own: "added by you", changed: "changed by you", hidden: "deleted" };

function Formulier({ form, setForm, busy, fout, onSave, onCancel }) {
  const zet = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <div className="p-3 my-2 rounded-md" style={{ border: "1px solid #C9A227" }}>
      <label className="block font-semibold">Sanskrit term
        <Input autoFocus value={form.term} maxLength={80} placeholder="e.g. asṛgdara" onChange={zet("term")} className="font-normal" /></label>
      <label className="block font-semibold mt-2">Meaning in English
        <Textarea rows={2} value={form.description} maxLength={400} placeholder="e.g. excessive menstruation; menorrhagia" onChange={zet("description")} className="font-normal" /></label>
      <label className="block font-semibold mt-2">Other spellings, separated by commas <span className="font-normal">(optional)</span>
        <Input value={form.variants} placeholder="e.g. asrigdara, asrgdara" onChange={zet("variants")} className="font-normal" /></label>
      {fout && <p className="mt-2" role="alert" style={{ color: "#8b1e1e" }}>{fout}</p>}
      <div className="flex gap-2" style={{ marginTop: 12 }}>
        <Button size="sm" disabled={busy || !form.term.trim()} onClick={onSave}>Save</Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  );
}

export default function GlossariumPaneel() {
  const [rows, setRows] = useState(props.rows || []);
  const [zoek, setZoek] = useState("");
  const [filter, setFilter] = useState("all");
  const [form, setForm] = useState(null);
  const [busy, setBusy] = useState(false);
  const [fout, setFout] = useState(null);
  const [melding, setMelding] = useState(null);

  useEffect(() => {  // zie on_open_glossary: pas melden als het paneel echt blijft staan
    const t = setTimeout(() => callAction({ name: "glossary_opened", payload: {} }), 400);
    return () => clearTimeout(t);
  }, []);

  const stuur = async (payload, klaar) => {
    if (busy) return;
    setBusy(true); setFout(null); setMelding(null);
    try {
      const res = await callAction({ name: "glossary_change", payload });
      const r = res && res.response;
      if (!r) setFout("This did not work. Please try again.");
      else if (r.error) setFout(r.error);
      else { setRows(r.rows); setForm(null); setMelding(klaar); }
    } catch (e) {
      setFout("This did not work. Please try again.");
    } finally {
      setBusy(false);
    }
  };
  const open = (r) => { setFout(null); setMelding(null); setForm(r ? { id: r.id, term: r.term, variants: r.variants.filter((v) => v !== r.term.toLowerCase()).join(", "), description: r.description } : LEEG); };
  const bewaar = () => stuur({ do: "save", ...form, variants: form.variants.split(",") }, `“${form.term.trim()}” has been saved.`);

  const actief = rows.filter((r) => r.status !== "hidden");
  const eigen = rows.filter((r) => r.status === "own" || r.status === "changed");
  const weg = rows.filter((r) => r.status === "hidden");
  const zichtbaar = useMemo(() => {
    const bron = filter === "mine" ? eigen : filter === "deleted" ? weg : actief;
    const q = plat(zoek).trim(), ql = los(zoek);
    return q ? bron.filter((r) => los([r.term, ...r.variants].join(" ")).includes(ql) || plat(r.description).includes(q)) : bron;
  }, [rows, zoek, filter]);

  const Knop = ({ id, n, children }) => (
    <Button size="sm" variant={filter === id ? "default" : "outline"} aria-pressed={filter === id} onClick={() => { setFilter(id); setForm(null); }}>{children} ({n})</Button>
  );
  const formulier = form && <Formulier form={form} setForm={setForm} busy={busy} fout={fout} onSave={bewaar} onCancel={() => { setForm(null); setFout(null); }} />;

  return (
    <div className="text-sm p-1" style={{ overflowWrap: "anywhere" }}>
      <p className="mb-3">If your question contains one of these terms or its meaning, VaidyaBot also searches the texts for the Sanskrit term and its spellings.</p>
      <div className="flex flex-wrap gap-2 mb-2">
        <Input aria-label="Search the glossary" placeholder="Search in Sanskrit or English…" value={zoek} onChange={(e) => setZoek(e.target.value)} style={{ flex: "1 1 200px" }} />
        <Button onClick={() => open(null)}>➕ New term</Button>
      </div>
      <div className="flex flex-wrap gap-2 mb-2">
        <Knop id="all" n={actief.length}>All terms</Knop>
        <Knop id="mine" n={eigen.length}>My changes</Knop>
        {weg.length > 0 && <Knop id="deleted" n={weg.length}>Deleted</Knop>}
      </div>
      {form && !form.id && formulier}
      {zichtbaar.length === 0 && <p className="mt-3">{zoek ? "No terms found." : "Nothing here yet."}</p>}
      {zichtbaar.map((r) => form && form.id === r.id ? <div key={r.id}>{formulier}</div> : (
        <div key={r.id} className="py-2" style={{ borderBottom: "1px solid rgba(128,128,128,0.25)" }}>
          <div className="flex items-center justify-between gap-2">
            <p style={{ minWidth: 0 }}><span className="font-semibold" style={kop}>{r.term}</span>
              {MERK[r.status] && <span className="text-xs ml-2 px-2 rounded-full" style={{ background: "#F6EFD9", color: "#6D2B22", whiteSpace: "nowrap", display: "inline-block" }}>{MERK[r.status]}</span>}</p>
            <div className="flex shrink-0">
              {r.status !== "hidden" && <Button size="sm" variant="ghost" disabled={busy} title="Edit" aria-label={`Edit ${r.term}`} onClick={() => open(r)}>✏️</Button>}
              {(r.status === "hidden" || r.status === "changed") && <Button size="sm" variant="ghost" disabled={busy} title="Put back the original" aria-label={`Put back the original of ${r.id}`} onClick={() => stuur({ do: "restore", id: r.id }, `“${r.id}” is back as it was in the original list.`)}>↩️</Button>}
              {r.status !== "hidden" && <Button size="sm" variant="ghost" disabled={busy} title="Delete" aria-label={`Delete ${r.term}`} onClick={() => stuur({ do: "delete", id: r.id }, r.status === "own" ? `“${r.term}” has been deleted.` : `“${r.term}” has been deleted. You can put it back under “Deleted”.`)}>🗑</Button>}
            </div>
          </div>
          <p>{r.description || <em>no meaning filled in</em>}</p>
          {r.variants.length > 1 && <p className="text-xs opacity-75">Spellings: {r.variants.join(", ")}</p>}
        </div>
      ))}
      {(melding || (!form && fout)) && (
        <p role={fout ? "alert" : "status"} className="p-2 rounded-md" style={{ position: "sticky", bottom: 8, marginTop: 8, background: "#F6EFD9", border: "1px solid #C9A227", color: fout ? "#8b1e1e" : "#3f6b2f" }}>
          {fout || `✓ ${melding}`}</p>
      )}
    </div>
  );
}
