import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

// eTexts naast SARIT: één vers (zijpaneel) of een heel hoofdstuk (in het gesprek).
// De verschillen worden in rag/compare.py bepaald; hier worden ze alleen getoond.
const KEUZES = [["etexts", "eTexts correct"], ["sarit", "SARIT correct"], ["variant", "Genuine variant"]];
const UITLEG = {
  "alleen eTexts": "Only in eTexts.",
  "alleen SARIT": "Only in SARIT.",
  "anders ingedeeld": "This text is in both versions, but is divided over the verses differently.",
};
const serif = { fontFamily: "Cambria, Georgia, serif" };
const lijn = { borderColor: "rgba(128,128,128,0.35)" };

export default function VergelijkPaneel() {
  const [alles, setAlles] = useState(false);
  const [lokaal, setLokaal] = useState({}); // id -> keuze van nu, alleen in het zijpaneel
  const [notitie, setNotitie] = useState({}); // id -> tekst van een open notitieveld
  const [fout, setFout] = useState(null);

  const rows = props.rows || [];
  const heelHoofdstuk = props.mode === "hoofdstuk";
  const keuzeVan = (r) => (r.id in lokaal ? lokaal[r.id] : r.chosen);
  const isVerschil = (r) => r.kind !== "gelijk" && r.kind !== "colofon";
  const verschillen = rows.filter(isVerschil);
  const zichtbaar = heelHoofdstuk && !alles ? verschillen : rows;
  const beoordeeld = verschillen.filter((r) => keuzeVan(r)).length;

  const bewaar = async (r, choice, note) => {
    setFout(null);
    const res = await callAction({ name: "save_choice", payload: { id: r.id, choice, note } });
    if (res && res.success === false) {
      setFout("Saving did not work. Please try again.");
      return;
    }
    const chosen = choice ? { choice, note } : null;
    if (heelHoofdstuk) {
      // in de props, niet in de state: Chainlit bouwt een paneel in het gesprek soms opnieuw op
      updateElement({ ...props, rows: rows.map((x) => (x.id === r.id ? { ...x, chosen } : x)) });
    } else {
      // in het zijpaneel juist niet: updateElement sluit daar het paneel
      setLokaal((l) => ({ ...l, [r.id]: chosen }));
    }
  };

  const ga = (work, section, chapter) =>
    callAction({ name: "open_compare", payload: { browse: true, work, section, chapter } });

  const tekst = (segs) => segs.map(([t, anders], i) =>
    anders ? (
      <mark key={i} style={{ background: "rgba(214,158,46,0.35)", color: "inherit",
                             textDecoration: "underline", textUnderlineOffset: "3px" }}>{t}</mark>
    ) : <span key={i}>{t}</span>);

  const kolom = (naam, ref, segs, extra) => (
    <div style={{ flex: "1 1 220px", minWidth: 0 }}>
      <div className="text-xs opacity-70">{naam}{ref ? ` · ${ref}` : ""}</div>
      {segs.length ? (
        <p className="text-sm whitespace-pre-wrap break-words" style={serif}>{tekst(segs)}</p>
      ) : <p className="text-sm italic opacity-60">(not present)</p>}
      {extra && <p className="text-xs italic opacity-70">{extra}</p>}
    </div>
  );

  const rij = (r) => {
    const k = keuzeVan(r);
    const open = r.id in notitie;
    return (
      <div key={r.id} className="border-t py-3" style={lijn}>
        <div className="flex flex-wrap gap-4">
          {kolom("eTexts", r.eRef, r.e)}
          {kolom("SARIT", r.sRef, r.s, r.sNote)}
        </div>
        {r.kind === "gelijk" && <p className="text-xs opacity-70 mt-1">✓ No difference, except possibly in spelling or punctuation.</p>}
        {UITLEG[r.kind] && <p className="text-xs italic opacity-80 mt-1">{UITLEG[r.kind]}</p>}
        {isVerschil(r) && (
          <div className="flex flex-wrap items-center gap-2 mt-2">
            {KEUZES.map(([id, label]) => (
              <Button key={id} size="sm" variant={k && k.choice === id ? "default" : "outline"}
                aria-pressed={!!k && k.choice === id}
                onClick={() => bewaar(r, k && k.choice === id ? "" : id, (k && k.note) || "")}>
                {k && k.choice === id ? "✓ " : ""}{label}
              </Button>
            ))}
            {k && !open && (
              <Button size="sm" variant="ghost"
                onClick={() => setNotitie((n) => ({ ...n, [r.id]: k.note || "" }))}>
                {k.note ? "✏️ note" : "+ note"}
              </Button>
            )}
          </div>
        )}
        {k && k.note && !open && <p className="text-xs mt-1">Note: {k.note}</p>}
        {k && open && (
          <div className="mt-2">
            <Textarea rows={2} value={notitie[r.id]} placeholder="Why do you choose this?"
              onChange={(e) => setNotitie((n) => ({ ...n, [r.id]: e.target.value }))} />
            <Button size="sm" className="mt-1" onClick={async () => {
              await bewaar(r, k.choice, notitie[r.id].trim());
              setNotitie(({ [r.id]: _, ...rest }) => rest);
            }}>Save note</Button>
          </div>
        )}
      </div>
    );
  };

  const kies = "text-sm rounded border px-2 py-1 bg-background text-foreground";
  let navigatie = null;
  if (heelHoofdstuk && props.toc) {
    const secties = props.toc[props.work].sections;
    const plat = secties.flatMap(([s, , hs]) => hs.map((h) => [s, h]));
    const nu = plat.findIndex(([s, h]) => s === props.section && h === props.chapter);
    const hoofdstukken = (secties.find(([s]) => s === props.section) || [0, "", []])[2];
    navigatie = (
      <div className="flex flex-wrap items-center gap-2 mb-2">
        <select aria-label="Text" className={kies} style={lijn} value={props.work}
          onChange={(e) => ga(e.target.value)}>
          {Object.entries(props.toc).map(([w, t]) => <option key={w} value={w}>{t.title}</option>)}
        </select>
        <select aria-label="Section" className={kies} style={lijn} value={props.section}
          onChange={(e) => ga(props.work, Number(e.target.value))}>
          {secties.map(([s, naam]) => <option key={s} value={s}>{naam}</option>)}
        </select>
        <select aria-label="Chapter" className={kies} style={lijn} value={props.chapter}
          onChange={(e) => ga(props.work, props.section, Number(e.target.value))}>
          {hoofdstukken.map((h) => <option key={h} value={h}>chapter {h}</option>)}
        </select>
        <Button size="sm" variant="outline" disabled={nu <= 0}
          onClick={() => ga(props.work, ...plat[nu - 1])}>← previous</Button>
        <Button size="sm" variant="outline" disabled={nu >= plat.length - 1}
          onClick={() => ga(props.work, ...plat[nu + 1])}>next →</Button>
      </div>
    );
  }

  return (
    <div className="p-1">
      {props.mode === "vers" && (
        <div className="flex flex-wrap gap-2 mb-3">
          {props.back && (
            <Button size="sm" variant="ghost"
              onClick={() => callAction({ name: "open_source", payload: { i: props.back } })}>← back to the source</Button>
          )}
          <Button size="sm" variant="outline"
            onClick={() => callAction({ name: "open_compare", payload: { work: props.work, section: props.section, chapter: props.chapter } })}>
            Compare whole chapter
          </Button>
        </div>
      )}
      {navigatie}
      {heelHoofdstuk && (
        <div className="flex flex-wrap items-center gap-3 mb-2 text-sm">
          <span>{verschillen.length} of {rows.length} passages differ; {beoordeeld} reviewed</span>
          <label className="flex items-center gap-1">
            <input type="checkbox" checked={alles} onChange={(e) => setAlles(e.target.checked)} />
            also show identical passages
          </label>
        </div>
      )}
      {fout && <p className="text-sm" role="alert" style={{ color: "#b3261e" }}>{fout}</p>}
      <div style={heelHoofdstuk ? { maxHeight: "65vh", overflowY: "auto" } : {}}>
        {zichtbaar.length ? zichtbaar.map(rij)
          : <p className="text-sm italic py-3">No differences in this chapter.</p>}
      </div>
      <p className="text-xs italic opacity-70 mt-2">
        Highlighted = different letters. Word division, punctuation and the spelling of nasals are ignored.
        Your choice is saved, but does not change the text itself.
      </p>
    </div>
  );
}
