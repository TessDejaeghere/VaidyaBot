import { useState } from "react";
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
  const nu = { ...props, ...bewerkt };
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
        inhoud && <p className="text-base whitespace-pre-wrap" style={{ fontFamily: "Cambria, Georgia, serif", fontSize: "1.125rem", lineHeight: 1.55 }}>{cursief(inhoud)}</p>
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

      {blok("Sanskrit (IAST)", nu.sanskrit, "text_iast")}
      {blok(props.lang === "en" || !nu.translation || (nu.corrected || []).includes("translation") ? "Proposed translation" : "Proposed translation (Dutch)",
            nu.translation || "(no translation available yet)", props.lang)}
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
                          <td className="pr-2 align-top italic">{w.lemma}</td>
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
    </div>
  );
}
