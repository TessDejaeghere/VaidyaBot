import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

// *raktapitta* -> cursief
const cursief = (t) => typeof t !== "string" ? t
  : t.split(/\*([^*\n]+)\*/).map((deel, i) => (i % 2 ? <em key={i}>{deel}</em> : deel));

// Zijpaneel voor één bronpassage, met inline correctie van vertaling/sanskriet
// en het melden van een foute verwijzing.
export default function BronPaneel() {
  const [editField, setEditField] = useState(null); // "nl" | "en" (vertaling) | "text_iast" | "melding"
  const [text, setText] = useState("");
  const [saved, setSaved] = useState(null);
  const [fb, setFb] = useState(null); // true | false | null
  const [open, setOpen] = useState({}); // opengeklapte commentaren
  const [woorden, setWoorden] = useState(false); // woordontleding opengeklapt
  const [bewerkt, setBewerkt] = useState({}); // net opgeslagen tekst
  const [cited, setCited] = useState(null); // waar de eigen artikelen dit vers aanhalen
  const [related, setRelated] = useState(null); // null = nog niet gezocht, "busy", of een lijst
  const [naslag, setNaslag] = useState(null); // planten bij dit vers, en de Sanskriettekst in woorden verdeeld
  const [uitleg, setUitleg] = useState(null); // {titel, stukken: [uitleg per woord], vast}: het venstertje onderaan
  const wachten = useRef(0);
  const nu = { ...props, ...bewerkt };

  const haalArtikelen = async (more) => {
    const r = await fetch(`/vb/articles/verse?id=${encodeURIComponent(props.id)}${more ? "&related=true" : ""}`);
    return r.ok ? (await r.json()).rows : [];
  };
  useEffect(() => {
    setCited(null);
    setRelated(null);
    let hier = true;
    setNaslag(null);
    setUitleg(null);
    fetch(`/vb/reference/verse?id=${encodeURIComponent(props.id)}`).then((r) => (r.ok ? r.json() : null)).then((r) => hier && setNaslag(r)).catch(() => {});
    if (props.hasArticles) haalArtikelen(false).then((r) => hier && setCited(r)).catch(() => {});
    return () => { hier = false; };
  }, [props.id]);
  const zoekVerwant = () => {
    setRelated("busy");
    haalArtikelen(true).then(setRelated).catch(() => setRelated([]));
  };
  const ZEKER = {
    quote: "✓ The article quotes this verse in Sanskrit.",
    exact: "The article names this verse by its number.",
    check: "Please check: the article gives only a number, and VaidyaBot worked out the text it belongs to.",
  };
  const artikel = (a, i, soort) => (
    <div key={`${soort}${i}`} className="mt-1">
      <Button variant="outline" size="sm" className="h-auto whitespace-normal text-left" onClick={() => setOpen((o) => ({ ...o, [soort + i]: !o[soort + i] }))}>
        {open[soort + i] ? "▾" : "▸"} {a.how === "check" ? "❔" : "📚"} {a.label}, PDF p. {a.page}{a.cited ? ` (cites ${a.cited})` : ""}
      </Button>
      {open[soort + i] && (
        <div className="mt-1 pl-3 text-base" style={{ borderLeft: "2px solid #C9A227", lineHeight: 1.55 }}>
          <p className="text-sm italic opacity-80">{a.title}{a.how ? `. ${ZEKER[a.how]}` : ""}{a.moved ? ` It gives another number (${a.cited}) than this edition.` : ""}</p>
          <p className="my-1" style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem" }}>… {a.text} …</p>
          <a href={`/vb/articles/${a.id}/pdf?p=${a.page}#page=${a.page}`} target="_blank" rel="noreferrer">📄 open the article on this page</a>
        </div>
      )}
    </div>
  );
  // -- uitleg bij een woord: aanwijzen toont ze, klikken zet ze vast --
  const zoekWoord = (w) => {
    const werkwoord = /person|participle|absolutive|gerundive|infinitive/.test(w.grammar || "");
    const vraag = `w=${encodeURIComponent(w.lemma)}${w.grammar ? `&verb=${werkwoord}` : ""}`;
    window.vbWoorden = window.vbWoorden || {}; // elk woord maar één keer ophalen
    return (window.vbWoorden[vraag] = window.vbWoorden[vraag] || fetch(`/vb/dictionary/word?${vraag}`).then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); })
      .catch(() => { delete window.vbWoorden[vraag]; return { word: w.lemma, parts: [], failed: true }; }));
  };
  const toon = async (titel, lijst, vast) => {
    clearTimeout(wachten.current);
    const beurt = (wachten.beurt = (wachten.beurt || 0) + 1);
    const stukken = (await Promise.all(lijst.map(zoekWoord))).map((r, i) => ({ ...r, grammar: lijst[i].grammar }));
    if (beurt === wachten.beurt) setUitleg((u) => (u?.vast && !vast ? u : { titel, stukken, vast }));
  };
  const woord = (key, tekst, lijst, stijl) => !lijst.length ? <span key={key}>{tekst}</span> : (
    <span key={key} role="button" tabIndex={0} className="vb-word" style={{ cursor: "pointer", ...stijl, ...(uitleg?.titel === tekst ? { background: "rgba(201,162,39,.28)" } : {}) }}
      onMouseEnter={() => { clearTimeout(wachten.current); wachten.current = setTimeout(() => toon(tekst, lijst, false), 180); }}
      onMouseLeave={() => clearTimeout(wachten.current)}
      onClick={() => toon(tekst, lijst, true)} onKeyDown={(e) => { if (e.key === "Enter") toon(tekst, lijst, true); }}>{tekst}</span>
  );
  const sanskriet = () => naslag?.tokens?.length > 0 && !bewerkt.sanskrit
    ? naslag.tokens.map(([t, w], i) => woord(i, t, w.map((j) => naslag.words[j]))) : cursief(nu.sanskrit);
  // in de vertaling staan Sanskrietwoorden cursief
  const vertaling = (t) => typeof t !== "string" ? t
    : t.split(/\*([^*\n]+)\*/).map((deel, i) => (i % 2 ? <em key={i}>{woord(i, deel, [{ lemma: deel }])}</em> : deel));
  const betekenis = (e) => (
    <div key={e.id} className="mt-1">
      <ul style={{ listStyle: "disc", paddingLeft: "1.1rem" }}>
        {e.senses.slice(0, uitleg.stukken.length > 1 ? 2 : 4).map(([g, t, m], i) => <li key={i}>{g && <span className="text-sm opacity-70">{g} </span>}{cursief(t)}{m && <span title="The dictionary refers to a medical text here"> 🩺</span>}</li>)}
      </ul>
      <button type="button" className="text-sm underline" style={{ color: "#6D2B22" }} onClick={() => window.vaidyaOpen("glossary", e.id)}>open <em>{e.head}</em> in the dictionary</button>
    </div>
  );
  const trefwoord = (e, met) => (
    <Button key={e.id} variant="outline" size="sm" className="h-auto whitespace-normal text-left" title="Open in the glossary"
      onClick={() => window.vaidyaOpen("glossary", e.id)}>
      <span><em>{e.iast}</em>{met && e.botanical ? `: ${e.botanical.split(";")[0]}` : ""}{e.sure === "check" ? " ❔" : ""}</span>
    </Button>
  );
  const NAAM = { nl: "translation", en: "translation", text_iast: "Sanskrit", melding: "report" };

  const geefFeedback = async (relevant) => {
    await callAction({
      name: "save_feedback",
      payload: { id: props.id, query: props.query || "", relevant,
                 conf: props.conf, rank: props.rank },
    });
    setFb(relevant);
  };

  const startEdit = (field) => {
    setEditField(field);
    setText(field === props.lang ? (nu.translation || "")
          : field === "text_iast" ? nu.sanskrit : "");
  };

  const save = async () => {
    if (!text.trim()) return;
    await callAction({
      name: "save_correction",
      payload: { id: props.id, field: editField, text: text.trim() },
    });
    const next = {};
    if (editField === props.lang) next.translation = text.trim();
    if (editField === "text_iast") next.sanskrit = text.trim();
    next.corrected = [...new Set([...(nu.corrected || []), editField === "melding" ? "reference (reported)" : NAAM[editField]])];
    setBewerkt((b) => ({ ...b, ...next })); // niet via updateElement: dat sluit het zijpaneel
    setSaved(editField);
    setEditField(null);
  };

  const blok = (kop, inhoud, veld) => (
    <div className="mb-3">
      <div className="flex items-center justify-between">
        <span className="font-semibold text-base" style={{ color: "#6D2B22" }}>{kop}</span>
        {veld && editField !== veld && (
          <Button variant="ghost" size="sm" onClick={() => startEdit(veld)}>✏️ edit</Button>
        )}
      </div>
      {veld && editField === veld ? (
        <div>
          <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={8}
            placeholder={veld === "melding" ? "Describe what is wrong with the reference…" : ""} />
          <div className="flex gap-2 mt-1">
            <Button size="sm" onClick={save}>Save</Button>
            <Button size="sm" variant="outline" onClick={() => setEditField(null)}>Cancel</Button>
          </div>
        </div>
      ) : (
        inhoud && <p className="text-base whitespace-pre-wrap" style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55 }}>{typeof inhoud === "string" ? cursief(inhoud) : inhoud}</p>
      )}
    </div>
  );

  return (
    <div className="p-1">
      <h3 className="font-bold" style={{ color: "#6D2B22" }}>{props.label}</h3>
      <p className="text-sm italic mb-2">
        {props.title}{props.carriedOver ? ` — ${props.carriedOver}` : ""}
        {(nu.corrected || []).length > 0 && (
          <span style={{ color: "#8a6d1a" }}> · ✏️ corrected by you: {nu.corrected.join(", ")}</span>
        )}
      </p>

      <div className="flex items-center gap-2 mb-3 text-base">
        <span className="opacity-80">Relevant to your question?</span>
        <Button variant={fb === true ? "default" : "outline"} size="sm"
          onClick={() => geefFeedback(true)}>👍</Button>
        <Button variant={fb === false ? "default" : "outline"} size="sm"
          onClick={() => geefFeedback(false)}>👎</Button>
        {fb !== null && <span className="text-sm" style={{ color: "#2c6e2f" }}>✓ saved</span>}
      </div>

      {blok("Sanskrit (IAST)", sanskriet(), "text_iast")}
      {naslag?.tokens?.length > 0 && !bewerkt.sanskrit && <p className="text-sm opacity-70 -mt-2 mb-3">Point at a word to see its meaning; click to keep it open.</p>}
      {blok(props.lang === "en" || !nu.translation || (nu.corrected || []).includes("translation") ? "Proposed translation" : "Proposed translation (Dutch)",
            vertaling(nu.translation) || "(no translation available yet)", props.lang)}
      {props.check && (
        <p className="text-sm mb-3" style={{ color: "#8a6d1a" }}>⚠ {props.checkNote ? `This translation is doubtful. ${props.checkNote} (Remark made by machine; please compare it with the Sanskrit.)` : "The automatic check marked this translation as doubtful. Please compare it with the Sanskrit."}</p>
      )}
      {(props.division || []).length > 0 && !bewerkt.translation && !bewerkt.sanskrit && (
        <div className="mb-3">
          <span className="font-semibold text-base" style={{ color: "#6D2B22" }}>Which part belongs to which verse</span>
          <p className="text-sm italic opacity-80">In this edition the verse number falls in the middle of the text. Divided by machine, not yet checked.</p>
          {props.division.map((d, i) => (
            <div key={i} className="mt-2 text-base" style={{ borderLeft: "2px solid #C9A227", paddingLeft: "0.75rem" }}>
              <p className="text-sm font-semibold">{d.what}</p>
              <p style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55 }}>{d.sanskrit}</p>
              <p style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55 }}>{cursief(d.translation)}</p>
            </div>
          ))}
        </div>
      )}
      {(props.words || []).length > 0 && !bewerkt.sanskrit && (
        <div className="mb-3">
          <Button variant="outline" size="sm" onClick={() => setWoorden(!woorden)}>
            {woorden ? "▾" : "▸"} Word by word
          </Button>
          {woorden && (
            <div className="mt-1">
              <p className="text-sm italic opacity-80">Made by machine (Dharmamitra) and not checked; mistakes are possible. "–" means that the model gave only the dictionary form.</p>
              {props.words.map((deel, i) => (
                <div key={i} className="mt-2">
                  <p className="text-base font-semibold" style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55 }}>{deel.line}</p>
                  <table className="w-full text-base">
                    <thead><tr className="text-sm text-left opacity-80">
                      <th className="pr-2 font-normal">In the text</th><th className="pr-2 font-normal">Dictionary form</th><th className="font-normal">Grammar</th>
                    </tr></thead>
                    <tbody>
                      {deel.words.map((w, j) => (
                        <tr key={j} style={{ borderTop: "1px solid #C9A22755" }}>
                          <td className="pr-2 align-top">{w.form || "–"}</td>
                          <td className="pr-2 align-top italic">{woord("l", w.lemma, [w])}</td>
                          <td className="align-top text-sm">{w.grammar}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
      {props.inserted && (
        <p className="text-sm mb-3" style={{ color: "#8a6d1a" }}>This edition includes here a passage that also occurs in the Aṣṭāṅgasaṅgraha.</p>
      )}
      {props.intro && blok("Introduced by the commentator", props.intro, null)}
      {props.variants && blok("Variants (ed.)", props.variants, null)}

      {(props.related || []).length > 0 && (
        <div className="mb-3">
          <span className="font-semibold text-base" style={{ color: "#6D2B22" }}>
            {props.isCommentary ? "The verse itself" : "Commentaries on this verse"}
          </span>
          {props.related.map((c) => (
            <div key={c.id} className="mt-1">
              <Button variant="outline" size="sm" onClick={() => setOpen((o) => ({ ...o, [c.id]: !o[c.id] }))}>
                {open[c.id] ? "▾" : "▸"} {c.who} ({c.ref})
              </Button>
              {open[c.id] && (
                <div className="mt-1 pl-3 text-base whitespace-pre-wrap" style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55, borderLeft: "2px solid #C9A227" }}>
                  <p className="mb-2">{c.sanskrit}</p>
                  <p>{cursief(c.translation) || "(no translation available yet)"}</p>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {naslag && naslag.plants.length > 0 && (
        <div className="mb-3">
          <span className="font-semibold text-base" style={{ color: "#6D2B22" }}>Plants in {props.isCommentary ? "the verse of this commentary" : "this verse"}</span>
            <div>
              <p className="text-sm opacity-80">🌿 With the botanical name if the book gives one (Singh &amp; Chunekar 1972; not always complete):</p>
              <div className="flex flex-wrap gap-1 mt-1">{naslag.plants.map((e) => trefwoord(e, true))}</div>
            </div>
        </div>
      )}

      {props.hasArticles && cited !== null && (
        <div className="mb-3">
          <span className="font-semibold text-base" style={{ color: "#6D2B22" }}>In your own articles</span>
          {cited.length > 0 ? cited.map((a, i) => artikel(a, i, "c")) : (
            <p className="text-sm opacity-80">None of your articles cites {props.isCommentary ? "the verse of this commentary" : "this verse"} by number.</p>
          )}
          <div className="mt-2">
            {related === null && <Button variant="outline" size="sm" onClick={zoekVerwant}>🔎 Look for related passages</Button>}
            {related === "busy" && <p className="text-sm" role="status">⏳ Looking in your articles…</p>}
            {Array.isArray(related) && (related.length > 0 ? (
              <div>
                <p className="text-sm italic opacity-80">Possibly related. Chosen by machine because the subject looks similar; the author does not cite this verse there.</p>
                {related.map((a, i) => artikel(a, i, "r"))}
              </div>
            ) : <p className="text-sm opacity-80" role="status">No other passage in your articles is clearly about the same subject.</p>)}
          </div>
        </div>
      )}

      <div className="mb-3">
        {editField === "melding" ? (
          blok("Report a wrong reference", "", "melding")
        ) : (
          <Button variant="outline" size="sm" onClick={() => startEdit("melding")}>
            🚩 reference is wrong
          </Button>
        )}
      </div>

      {props.canCompare && (
        <div className="mb-3">
          <Button variant="outline" size="sm"
            onClick={() => window.vaidyaOpen("compare", props.id)}>
            🔍 Compare versions
          </Button>
        </div>
      )}

      <div className="flex gap-3 text-base mb-2">
        {props.pdfLink && <a href={props.pdfLink} target="_blank" rel="noreferrer">📖 edition PDF p. {props.pdfPage}</a>}
        {props.webLink && <a href={props.webLink} target="_blank" rel="noreferrer">🌐 read online (eSuśruta)</a>}
      </div>

      {saved && <p className="text-sm" style={{ color: "#2c6e2f" }}>{saved === "melding" ? "✓ Your report has been saved for the administrator."
        : `✓ Your ${NAAM[saved]} has been saved and is shown from now on.`}</p>}
      <p className="text-sm italic mt-2 opacity-70">Edition: {props.edition}</p>

      {uitleg && (
        <div role="status" style={{ position: "sticky", bottom: 0, maxHeight: "42vh", overflowY: "auto", background: "#fff", color: "#1f1a17", border: "1px solid #C9A227", borderRadius: 8,
          boxShadow: "0 -4px 14px rgba(0,0,0,.14)", padding: "8px 12px", marginTop: 12, zIndex: 5, lineHeight: 1.45 }}>
          <div className="flex items-start justify-between gap-2">
            <span className="font-semibold" style={{ color: "#6D2B22", fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem" }}>{uitleg.titel.replace(/[|0-9]+/g, "")}</span>
            <button type="button" aria-label="Close the explanation" onClick={() => setUitleg(null)} style={{ padding: "0 6px" }}>✕</button>
          </div>
          {uitleg.stukken.map((s, i) => (
            <div key={i} className="mt-1" style={i ? { borderTop: "1px solid #C9A22755", paddingTop: 4 } : {}}>
              <p><em style={{ fontWeight: 600 }}>{s.word}</em>{s.grammar && <span className="text-sm opacity-70"> · {s.grammar}</span>}</p>
              {s.own && <p>📖 <b>Your glossary:</b> {s.own.description}</p>}
              {s.plant && <p>🌿 <button type="button" className="underline" onClick={() => window.vaidyaOpen("glossary", s.plant.id)}>{s.plant.botanical ? <em>{s.plant.botanical.split(";")[0]}</em> : "plant name"}</button></p>}
              {s.parts.map((p, j) => (
                <div key={j}>
                  {(s.parts.length > 1 || p.note) && <p className="text-sm opacity-80">{p.note || <em>{p.word}</em>}</p>}
                  {p.entries.slice(0, s.parts.length > 1 ? 1 : 2).map(betekenis)}
                </div>
              ))}
              {!s.parts.length && !s.own && !s.plant && <p className="text-sm opacity-80">{s.failed ? "The explanation could not be loaded." : "Not found in the dictionary."}</p>}
            </div>
          ))}
          <p className="text-sm italic opacity-70 mt-1">Monier-Williams 1899, a general dictionary. The word was analysed by machine; please check.{uitleg.vast ? "" : " Click the word to keep this open."}</p>
        </div>
      )}
    </div>
  );
}
