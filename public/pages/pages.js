// De pagina's uit het menu links. Het adres zegt welke: /vb/page#glossary, #notes, #articles, #compare, #share of #key. Gegevens: app/pages.py.
const main = document.getElementById("page");
const [PAGE, FIRST] = location.hash.slice(1).split(":").map(decodeURIComponent);

/** h("p.small", {title: "…"}, "tekst", h("b", "…")): tekst gaat altijd als tekst in de pagina, nooit als html. */
function h(tag, ...rest) {
  const [name, ...classes] = tag.split("."), el = document.createElement(name);
  if (classes.length) el.className = classes.join(" ");
  const props = rest[0] && typeof rest[0] === "object" && !(rest[0] instanceof Node) && !Array.isArray(rest[0]) ? rest.shift() : {};
  for (const [k, v] of Object.entries(props)) {
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "value") queueMicrotask(() => { el.value = v; });
    else if (v === true) el.setAttribute(k, "");
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  el.append(...rest.flat(9).filter((x) => x != null && x !== false && x !== ""));
  return el;
}
const FAILED = "This did not work. Please try again.";
async function api(path, body) {
  const r = await fetch(`/vb/${path}`, body === undefined ? {} : body instanceof FormData ? { method: "POST", body }
    : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  if (!r.ok) throw new Error(r.status);
  return r.json();
}
const button = (label, onclick, props = {}, cls = "") => h(`button${cls}`, { type: "button", onclick, ...props }, label);
const plain = (label, onclick, props) => button(label, onclick, props, ".plain");
const field = (label, input, hint) => h("label", label, hint && h("span", ` ${hint}`), input);
const message = (text, error) => text && h(`p.message${error ? ".error" : ""}`, { role: error ? "alert" : "status" }, error ? text : `✓ ${text}`);

/** Tekent opnieuw en houdt de scrollstand vast. */
function draw(...content) {
  const y = scrollY;
  main.replaceChildren(...content.flat(9).filter(Boolean));
  scrollTo(0, y);
}
const waiting = (title, text = "Loading…") => draw(h("h1", title), h("p.small", { role: "status" }, text));

// -- glossarium ----------------------------------------------------------------
const flat = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/sh/g, "s").replace(/ch/g, "c").replace(/ri/g, "r").replace(/[^a-z0-9]+/g, " ");
const loose = (s) => flat(s).replace(/ /g, "").replace(/d$/, "t"); // yonivyāpad = yonivyāpat

const GLOSSARY = [["terms", "My terms"], ["sc", "🌿 Plant names"], ["mw", "Dictionary"]];
const glossaryTabs = (now) => h("div.tabs", GLOSSARY.map(([k, label]) => button(label, () => { if (k !== now) glossaryTab(k); }, { "aria-pressed": String(k === now) })));
let glossaryNow = null;
function glossaryTab(k, entry) {
  glossaryNow = k;
  if (k === "terms") terms(); else if (k === "mw") dictionary(entry); else reference(k, entry);
}
/** first: een trefwoord uit een naslagwerk, bijvoorbeeld "sc112" of "mw500" (vanuit het bronpaneel). */
function glossary(first) {
  const go = (id) => /^(?:sc|mw)\d+$/.test(id || "") ? glossaryTab(id.slice(0, 2), id) : !glossaryNow && glossaryTab("terms");
  go(first);
  return go;
}

const BOOKS = {
  sc: { title: "Singh & Chunekar 1972", placeholder: "Sanskrit or botanical name, e.g. aśoka or Saraca…",
    lead: "Plant names in Caraka, Suśruta and Aṣṭāṅgahṛdaya, with the places where each name occurs and, for part of them, the botanical name.",
    source: "T. B. Singh and K. C. Chunekar, Glossary of Vegetable Drugs in Bṛhattrayī (Varanasi, 1972). Botanical names as in the book." },
};
const TEXTS = { "C.S.": "Caraka", "S.S.": "Suśruta", "A.H.": "Aṣṭāṅgahṛdaya" };
function reference(book, first) {
  const B = BOOKS[book], out = h("div"), STATUS = { probable: "reading probable", check: "❔ reading uncertain" };
  let timer = 0, asked = 0;
  const search = h("input", { type: "search", "aria-label": `Search ${B.title}`, placeholder: B.placeholder, oninput: () => { clearTimeout(timer); timer = setTimeout(look, 250); } });
  const name = (e) => [h("span.term.serif", e.iast), " ", h("span.small", { lang: "sa" }, e.deva), e.gender && h("span.small", ` ${e.gender}`), STATUS[e.sure] && h("span.tag", STATUS[e.sure])];
  const botanical = (e) => [e.botanical && h("p", "🌿 ", h("em", e.botanical)), e.also && h("p.small", `Also discussed: ${e.also}`)];
  async function look() {
    const mine = ++asked, q = search.value.trim();
    if (!q) { out.replaceChildren(h("p.small", "Type a word to search. Diacritics are not needed.")); return; }
    try {
      const r = await api(`reference/search?q=${encodeURIComponent(q)}`);
      if (mine !== asked) return;
      out.replaceChildren(!r.available ? h("p", "This glossary is not on this computer yet.") : r.rows.length ? h("div", r.total > r.rows.length && h("p.small", `${r.total.toLocaleString("en")} words found; the first ${r.rows.length} are shown.`),
        r.rows.map((e) => h("div.item", h("div.head", h("p", name(e)), h("div.tools", plain(e.cited ? `${e.cited} place${e.cited === 1 ? "" : "s"} ▸` : "open ▸", () => show(e.id), { "aria-label": `Open ${e.iast}` }))), botanical(e))))
        : h("p", q.length < 2 ? "Please type at least two letters." : "No words found."));
    } catch { if (mine === asked) out.replaceChildren(message(FAILED, true)); }
  }
  async function show(id) {
    const mine = ++asked;
    let e;
    try { e = await api(`reference/entry?id=${id}`); } catch { out.replaceChildren(message(FAILED, true)); return; }
    if (mine !== asked) return;
    const texts = [...new Set(e.cites.map((c) => c.text))];
    const place = (c) => {
      const label = `${c.place}${c.by ? ` (${c.by})` : ""}`;
      if (!c.verse) return h("span.place", label);
      const b = plain(`${c.how === "number" ? "❔ " : ""}${label}`, () => verse(c, b), { "aria-expanded": "false", title: "Show this verse" });
      return b;
    };
    out.replaceChildren(h("div", h("p", plain(search.value.trim() ? "← Search results" : "← Back", look)),
      h("h2", name(e)), botanical(e),
      e.under && h("p.small", "Under: ", plain(e.under.iast, () => show(e.under.id))),
      h("p", h("a", { href: e.scan, target: "_blank", rel: "noreferrer" }, `📖 page ${e.page} of the book`), h("span.small", " (archive.org, needs internet)")),
      e.cites.length > 0 && h("h2", "Where it occurs"),
      e.cites.some((c) => c.verse) && h("p.small", "Click a place to read the verse.", e.cites.some((c) => c.how === "number") && " ❔ = the number exists, but VaidyaBot did not find the word in that verse."),
      texts.map((t) => h("div.item", h("p", h("b", TEXTS[t] || t)), h("div.places", e.cites.filter((c) => c.text === t).map(place)))),
      e.below.length > 0 && [h("h2", "Words listed under this one"), h("div.places", e.below.map((x) => plain(x.iast, () => show(x.id))))]));
    scrollTo(0, 0);
  }
  async function verse(c, b) {
    const box = b.closest(".item"), open = box.querySelector(".verse"), again = b.getAttribute("aria-expanded") === "true";
    open?.remove();
    box.querySelectorAll("[aria-expanded=true]").forEach((x) => x.setAttribute("aria-expanded", "false"));
    if (again) return;
    b.setAttribute("aria-expanded", "true");
    const spot = h("div.verse", h("p.small", { role: "status" }, "Loading… Just after starting VaidyaBot this can take a minute."));
    box.append(spot);
    try {
      const v = await api(`reference/text?id=${encodeURIComponent(c.verse)}`);
      spot.replaceChildren(h("div", h("p", h("b", v.label)),
        c.how === "moved" && h("p.small", `The book says ${c.place}. It uses an edition with other verse numbers; VaidyaBot found the word here.`),
        c.how === "number" && h("p.small", "Please check: VaidyaBot did not find this word here. It can have another spelling, or another verse number in the book’s edition."),
        h("p.serif", v.sanskrit), h("p.serif", v.translation ? v.translation.split(/\*([^*\n]+)\*/).map((t, i) => i % 2 ? h("em", t) : t) : "(no translation available yet)")));
    } catch { spot.replaceChildren(message(FAILED, true)); }
  }
  draw(h("h1", "Glossary"), glossaryTabs(book), h("p.lead", B.lead), h("div.row", search), out,
    h("p.small.source", `Source: ${B.source} Index by `, h("a", { href: "https://github.com/sushrutaproject/glossaries", target: "_blank", rel: "noreferrer" }, "The Sushruta Project"),
      " (", h("a", { href: "https://creativecommons.org/licenses/by/4.0/", target: "_blank", rel: "noreferrer" }, "CC BY 4.0"), "), read from scans by machine, so mistakes are possible. VaidyaBot compared the places with its own texts."));
  if (first) show(first); else { look(); search.focus(); }
}

/** Monier-Williams. In de uitleg staat Sanskriet tussen sterretjes; een klik erop zoekt dat woord op. */
function dictionary(first) {
  const out = h("div");
  let timer = 0, asked = 0;
  const search = h("input", { type: "search", "aria-label": "Search the dictionary", placeholder: "Sanskrit word, e.g. garbha or raktapitta, or an English word…", oninput: () => { clearTimeout(timer); timer = setTimeout(look, 250); } });
  const find = (word) => { search.value = word; look(); scrollTo(0, 0); };
  const rich = (text) => text.split(/\*([^*\n]+)\*/).map((t, i) => i % 2 ? h("em.word", { role: "button", tabindex: "0", title: "Look up this word", onclick: () => find(t), onkeydown: (e) => { if (e.key === "Enter") find(t); } }, t) : t);
  const sense = ([gender, text, medical]) => h("li", gender && h("span.small", `${gender} `), rich(text), medical && h("span.tag", { title: "The dictionary refers to a medical text here" }, "medical text"));
  async function look() {
    const mine = ++asked, q = search.value.trim();
    if (!q) { out.replaceChildren(h("p.small", "Type a word to search. Diacritics are not needed. An English word works too, if it is not a Sanskrit word.")); return; }
    try {
      const r = await api(`dictionary/search?q=${encodeURIComponent(q)}`);
      if (mine !== asked) return;
      out.replaceChildren(!r.available ? h("p", "The dictionary is not on this computer yet.") : r.rows.length ? h("div",
        r.english && h("p.small", "Not found as a Sanskrit word. These entries have it in their explanation:"),
        r.total > r.rows.length && h("p.small", `${r.total.toLocaleString("en")} words found; the first ${r.rows.length} are shown.`),
        r.rows.map((e) => h("div.item", h("div.head", h("p", h("span.term.serif", e.head)), h("div.tools", plain(e.more > 0 ? `${e.more} more ▸` : "open ▸", () => show(e.id), { "aria-label": `Open ${e.head}` }))), h("ul", e.senses.slice(0, 3).map(sense))))) : h("p", "No words found."));
    } catch { if (mine === asked) out.replaceChildren(message(FAILED, true)); }
  }
  async function show(id) {
    const mine = ++asked;
    let e;
    try { e = await api(`dictionary/entry?id=${id}`); } catch { out.replaceChildren(message(FAILED, true)); return; }
    if (mine !== asked) return;
    const senses = e.senses.flatMap(([g, t, m]) => t.split("\n").map((part, i) => [i ? "" : g, part.trim(), m && !e.verb])).filter((s) => s[0] || s[1]);
    out.replaceChildren(h("div", h("p", plain(search.value.trim() ? "← Search results" : "← Back", look)),
      h("h2", h("span.serif", e.parts), e.parts !== e.head && h("span.small", ` (${e.head})`)),
      h("ol", senses.map(sense)), h("p.small", `Printed dictionary, page ${e.page}.`)));
    scrollTo(0, 0);
  }
  draw(h("h1", "Glossary"), glossaryTabs("mw"),
    h("p.lead", "Monier-Williams, the large Sanskrit–English dictionary of 1899. It is a general dictionary, so a medical text can use a word in a narrower sense. ", h("span.tag", "medical text"), " marks meanings for which the dictionary itself refers to Suśruta, Caraka or another medical text."),
    h("div.row", search), out,
    h("p.small.source", "Source: M. Monier-Williams, A Sanskrit-English Dictionary (Oxford, 1899). Digital edition: ", h("a", { href: "https://www.sanskrit-lexicon.uni-koeln.de", target: "_blank", rel: "noreferrer" }, "Cologne Digital Sanskrit Dictionaries"),
      ", © The Sanskrit Library and Thomas Malten, ", h("a", { href: "https://creativecommons.org/licenses/by-nc-sa/3.0/", target: "_blank", rel: "noreferrer" }, "CC BY-NC-SA 3.0"), " (not for commercial use). For VaidyaBot the frequent abbreviations were written in full."));
  if (first) show(first); else { look(); search.focus(); }
}

function terms() {
  const TAG = { own: "added by you", changed: "changed by you", hidden: "deleted" };
  let rows = [], filter = "all", form = null, note = null, busy = false;
  const list = h("div"), foot = h("div"), filters = h("div.row"), newForm = h("div");
  const search = h("input", { type: "search", "aria-label": "Search the glossary", placeholder: "Search in Sanskrit or English…", oninput: () => fill() });

  async function send(payload, done) {
    if (busy) return;
    busy = true;
    try {
      const r = await api("glossary", payload);
      if (r.error) note = [r.error, true];
      else { rows = r.rows; form = null; note = [done]; }
    } catch { note = [FAILED, true]; }
    busy = false;
    fill();
  }
  function open(r) {
    form = { id: r?.id || "", term: r?.term || "", description: r?.description || "",
      variants: r ? r.variants.filter((v) => v !== r.term.toLowerCase()).join(", ") : "" };
    note = null;
    fill();
    main.querySelector(".form input")?.focus();
  }
  function editor() {
    const input = (k, max, placeholder, tag = "input") =>
      h(tag, { type: tag === "input" ? "text" : null, rows: tag === "textarea" ? 2 : null, maxlength: max, placeholder, value: form[k],
        oninput: (e) => { form[k] = e.target.value; save.disabled = !form.term.trim(); } });
    const save = button("Save", () => send({ do: "save", ...form, variants: form.variants.split(",") }, `“${form.term.trim()}” has been saved.`),
      { disabled: !form.term.trim() }, ".main");
    return h("div.form", field("Sanskrit term", input("term", 80, "e.g. asṛgdara")),
      field("Meaning in English", input("description", 400, "e.g. excessive menstruation; menorrhagia", "textarea")),
      field("Other spellings, separated by commas", input("variants", 600, "e.g. asrigdara, asrgdara"), "(optional)"),
      h("div.row", save, plain("Cancel", () => { form = null; note = null; fill(); })));
  }
  function fill() {
    const sets = { all: rows.filter((r) => r.status !== "hidden"), mine: rows.filter((r) => ["own", "changed"].includes(r.status)), deleted: rows.filter((r) => r.status === "hidden") };
    if (filter === "deleted" && !sets.deleted.length) filter = "all";
    const q = flat(search.value).trim(), ql = loose(search.value);
    const named = (r) => [r.term, r.iast || "", ...r.variants].some((v) => loose(v).includes(ql));
    const hits = q ? sets[filter].filter((r) => named(r) || flat(r.description).includes(q)) : sets[filter];
    const seen = q ? [...hits.filter(named), ...hits.filter((r) => !named(r))] : hits; // eerst de term zelf, dan wie hem in de uitleg heeft
    filters.replaceChildren(...[["all", "All terms"], ["mine", "My changes"], ["deleted", "Deleted"]].filter(([k]) => k !== "deleted" || sets.deleted.length)
      .map(([k, label]) => button(`${label} (${sets[k].length})`, () => { filter = k; form = null; fill(); }, { "aria-pressed": String(filter === k) })));
    newForm.replaceChildren(...(form && !form.id ? [editor()] : []));
    list.replaceChildren(...(seen.length ? seen.map((r) => form?.id === r.id ? editor() : h("div.item",
      h("div.head", h("p", h("span.term", r.term), r.iast && r.iast !== r.term.toLowerCase() && h("em.iast", r.iast), TAG[r.status] && h("span.tag", TAG[r.status])),
        h("div.tools",
          r.status !== "hidden" && plain("✏️", () => open(r), { title: "Edit", "aria-label": `Edit ${r.term}` }),
          ["hidden", "changed"].includes(r.status) && plain("↩️", () => send({ do: "restore", id: r.id }, `“${r.id}” is back as it was in the original list.`),
            { title: "Put back the original", "aria-label": `Put back the original of ${r.id}` }),
          r.status !== "hidden" && plain("🗑", () => send({ do: "delete", id: r.id }, `“${r.term}” has been deleted.${r.status === "own" ? "" : " You can put it back under “Deleted”."}`),
            { title: "Delete", "aria-label": `Delete ${r.term}` }))),
      h("p", r.description || h("em", "no meaning filled in")),
      r.variants.length > 1 && h("p.small", `Spellings: ${r.variants.join(", ")}`))) : [h("p", search.value ? "No terms found." : "Nothing here yet.")]));
    foot.replaceChildren(...(note ? [message(...note)] : []));
    foot.className = note ? "foot" : "";
  }
  waiting("Glossary");
  api("glossary").then((r) => {
    if (glossaryNow !== "terms") return;
    rows = r.rows;
    draw(h("h1", "Glossary"), glossaryTabs("terms"), h("p.lead", "If your question contains one of these terms or its meaning, VaidyaBot also searches the texts for the Sanskrit term and its spellings."),
      h("div.row", h("div", { style: "flex: 1 1 240px" }, search), button("➕ New term", () => open(null), {}, ".main")), filters, newForm, list, foot);
    fill();
  }).catch(() => glossaryNow === "terms" && draw(h("h1", "Glossary"), glossaryTabs("terms"), message(FAILED, true)));
}

// -- notities ------------------------------------------------------------------
function noteList() {
  const KINDS = { rule: "For every question", remark: "About a subject", passage: "Passages that belong with a question" };
  let rows = null, edit = null, note = null;
  async function load(body, done) {
    try { rows = (await api("notes", body)).rows; edit = null; note = done ? [done] : null; } catch { note = [FAILED, true]; }
    fill();
  }
  function item(n) {
    const editing = edit?.id === n.note_id;
    const area = editing && h("textarea", { rows: 3, maxlength: 600, value: edit.text, oninput: (e) => { edit.text = e.target.value; } });
    return h("div.item", editing ? area : h("p", n.kind === "passage" ? n.refs : n.text),
      n.question && n.kind !== "rule" && h("p.small", `With the question: ${n.question}`),
      h("div.tools", editing
        ? [button("Save", () => edit.text.trim() && load({ do: "edit", id: n.note_id, text: edit.text }, "Your note has been saved."), {}, ".main"), plain("Cancel", () => { edit = null; fill(); })]
        : [n.kind !== "passage" && plain("✏️ edit", () => { edit = { id: n.note_id, text: n.text }; fill(); main.querySelector("textarea")?.focus(); }),
          plain("🗑 delete", () => load({ do: "delete", id: n.note_id }, "The note has been deleted."))]));
  }
  const fill = () => draw(h("h1", "My notes"),
    h("p.lead", "VaidyaBot reads your notes with the questions they fit. You add them in the chat, with the buttons below an answer: “A passage is missing” or “Adjust this answer”."),
    rows && !rows.length && h("p", "You have no notes yet."),
    rows && Object.entries(KINDS).map(([k, title]) => rows.some((n) => n.kind === k) && [h("h2", title), rows.filter((n) => n.kind === k).map(item)]),
    note && message(...note));
  waiting("My notes", "Loading… Just after starting VaidyaBot this can take a minute.");
  load();
  return () => { if (!edit) load(); }; // in het gesprek kan er intussen een notitie bijgekomen zijn
}

// -- de literatuur die al in VaidyaBot zit (alleen titels) ---------------------------
function literature(counted) {
  const list = h("div"), status = h("p.small", { role: "status" }), more = h("div.row");
  const search = h("input", { type: "search", "aria-label": "Search the literature", placeholder: "Search by author, title, year or subject…",
    oninput: () => { clearTimeout(timer); timer = setTimeout(() => load(0), 250); } });
  let timer, last = 0;
  async function load(start) {
    const turn = ++last;
    try {
      const r = await api(`literature?q=${encodeURIComponent(search.value)}&start=${start}`);
      if (turn !== last) return; // intussen is er verder getypt
      if (!start) list.replaceChildren();
      list.append(...r.rows.map((w) => h("div.item", h("p", w.citation, " ", h("a", { href: w.url, target: "_blank", rel: "noreferrer" }, w.link)))));
      const shown = start + r.rows.length;
      status.textContent = r.found ? `${r.found.toLocaleString("en")} ${r.found === 1 ? "work" : "works"}${search.value.trim() ? " found" : ", the most recent first"}` : "No works found. Try fewer words.";
      more.replaceChildren(...(shown < r.found ? [button("Show more", () => load(shown))] : []));
      if (!start && !search.value) counted(r.all);
    } catch { status.textContent = FAILED; }
  }
  load(0);
  return h("div", h("p.lead", "This literature comes with VaidyaBot: the bibliography of Dominik Wujastyk. The suggestions under “Further reading” are chosen from this list."),
    h("p.lead", h("b", "VaidyaBot knows only the titles; it has not read these works."), " To use an article in the answers, add its PDF under “My articles”."),
    h("div.row", h("div", { style: "flex: 1 1 100%" }, search)), status, list, h("p.small", "“open” goes to the work itself; “find” searches for it in Google Scholar."), more);
}

// -- eigen artikelen -----------------------------------------------------------
function articles(first) {
  let rows = [], maxMb = 50, edit = null, sure = null, log = [], busy = false, reading = null;
  let tab = "mine", all = null; // all = aantal werken dat al in VaidyaBot zit
  let found = null, asked = 0; // found: null, "busy", "failed" of de gevonden fragmenten
  const question = h("input", { type: "search", "aria-label": "Search your articles", placeholder: "Ask a question or type a few words…",
    onkeydown: (e) => { if (e.key === "Enter") look(); } });
  async function look(text) {
    if (text !== undefined) question.value = text;
    if (question.value.trim().length < 3) { found = null; fill(); return; }
    const turn = ++asked;
    found = "busy";
    fill();
    let r;
    try { r = (await api(`articles/search?q=${encodeURIComponent(question.value)}`)).rows; } catch { r = "failed"; }
    if (turn === asked) { found = r; fill(); }
  }
  const shown = (r) => { // lange fragmenten eerst kort
    const cut = r.text.length > 520 ? r.text.lastIndexOf(" ", 450) : 0, p = h("p.serif", `… ${cut ? r.text.slice(0, cut) : r.text} …`);
    if (cut) p.append(" ", plain("show all", () => p.replaceChildren(`… ${r.text} …`)));
    return p;
  };
  const passage = (r) => h("div.item", h("p", h("span.term", r.label), `, PDF p. ${r.page}`), h("p.small", r.title), shown(r),
    h("div.tools", plain("📄 open on this page", () => { reading = { ...r, back: "← Search results" }; fill(); })));
  const results = () => found === "busy" ? h("p", { role: "status" }, "⏳ Searching your articles…") : found === "failed" ? message(FAILED, true)
    : found && h("div", h("h2", "Passages that fit best"), h("p.small", { role: "status" }, found.length ? "These are the authors’ own words, the best match first. The last ones may not be about your question." : "Nothing found."),
      found.map(passage), h("div.row", button("Clear the search", () => { asked++; question.value = ""; found = null; fill(); })), h("h2", "All my articles"));
  const works = literature((n) => { if (n !== all) { all = n; if (!reading) fill(); } });
  const tabs = () => h("div.tabs", [["mine", `My articles (${rows.length})`], ["known", `Already in VaidyaBot${all === null ? "" : ` (${all.toLocaleString("en")})`}`]]
    .map(([k, label]) => button(label, () => { tab = k; fill(); }, { "aria-pressed": String(tab === k) })));
  const picker = h("input", { type: "file", accept: "application/pdf,.pdf", multiple: true, hidden: true, onchange: () => { add([...picker.files]); picker.value = ""; } });

  async function add(files) {
    if (busy || !files.length) return;
    busy = true;
    log = [];
    const watch = setInterval(async () => { // een boek inlezen kan minuten duren
      try {
        const p = await api("articles/progress"), line = main.querySelector("[data-progress]");
        if (line) line.replaceChildren(...(p.total ? [h("progress", { value: p.done, max: p.total }), ` ${Math.round(100 * p.done / p.total)}%`] : []));
      } catch { /* volgende keer */ }
    }, 1000);
    for (const [i, f] of files.entries()) {
      log.push([`⏳ Reading ${i + 1} of ${files.length}: ${f.name}…`]);
      fill();
      let line;
      try {
        if (f.size > maxMb * 1048576) line = [`⚠️ ${f.name}: this file is larger than ${maxMb} MB.`, true];
        else {
          const body = new FormData();
          body.append("file", f);
          const r = await api("articles/file", body);
          if (r.rows) rows = r.rows;
          line = r.error ? [`⚠️ ${f.name}: ${r.error}`, true] : [`✅ ${f.name}: added as ${r.added}.`];
        }
      } catch { line = [`⚠️ ${f.name}: ${FAILED}`, true]; }
      log[log.length - 1] = line;
      fill();
    }
    clearInterval(watch);
    busy = false;
    fill();
  }
  async function change(body) {
    try { rows = (await api("articles", body)).rows; edit = sure = null; log = []; } catch { log = [[FAILED, true]]; }
    fill();
  }
  function item(a) {
    if (edit?.id === a.id) {
      const input = (k) => h("input", { type: "text", value: edit[k] || "", oninput: (e) => { edit[k] = e.target.value; } });
      return h("div.form", field("Author", input("author")), field("Year", input("year")), field("Title", input("title")),
        h("div.row", button("Save", () => edit.title.trim() && change({ do: "edit", ...edit }), {}, ".main"), plain("Cancel", () => { edit = null; fill(); })));
    }
    const online = h("input", { type: "checkbox", checked: a.online === true, onchange: (e) => change({ do: "edit", id: a.id, online: e.target.checked }) });
    return h("div.item", h("p", h("span.term", a.author || "Author unknown"), a.year ? ` (${a.year})` : "", `. ${a.title}`), h("p.small", `${a.file}, ${a.pages} pages`), h("label.inline.small", online, "May be summarised online"),
      h("div.tools", plain("📄 open", () => { reading = a; fill(); }), plain("✏️ edit", () => { edit = { id: a.id, author: a.author, year: a.year, title: a.title }; fill(); }),
        sure === a.id ? [button("Delete this article from VaidyaBot?", () => change({ do: "delete", id: a.id }), {}, ".plain.danger"), plain("Cancel", () => { sure = null; fill(); })]
          : plain("🗑 delete", () => { sure = a.id; fill(); })));
  }
  function fill() {
    main.className = reading ? "full" : "";
    if (reading) {
      draw(h("div.row", button(reading.back || "← My articles", () => { reading = null; fill(); }), h("span.small", reading.title)), h("iframe", { src: `/vb/articles/${reading.id}/pdf${reading.page ? `?p=${reading.page}#page=${reading.page}` : ""}`, title: reading.title }));
      return;
    }
    if (tab === "known") { draw(h("h1", "Articles"), tabs(), works); return; }
    draw(h("h1", "Articles"), tabs(), h("p.lead", "Add research articles as PDF. VaidyaBot finds the verses they cite and shows them next to those verses (📚), and you can search the articles here."),
      h("p.lead", h("b", "Your articles stay on this computer."), " Only passages of an article that you mark below as “May be summarised online” can be sent out. Searching here works without internet and costs nothing."),
      h("div.row", button(busy ? "Reading…" : "➕ Add a PDF", () => picker.click(), { disabled: busy }, ".main")),
      h("div", { role: "status" }, log.map(([t, bad]) => h(`p${bad ? ".error" : ""}`, t)),
        busy && h("p", { "data-progress": true }),
        !busy && log.some(([, bad]) => !bad) && h("p", "Please check author, year and title below, and correct them where needed.")),
      rows.length > 0 && h("div.row", { style: "flex-wrap: nowrap" }, question, button("Search", () => look(), { disabled: found === "busy" }, ".main")), results(),
      rows.length ? [rows.map(item), h("p.small", "“May be summarised online”: with a question in the chat, a few short passages of this article go to the online service (OpenRouter), and you get a part “What scholars say” below the answer. Switch it on only for articles that you may share in this way, for example open-access articles.")]
        : h("p", "You have no articles yet."), picker);
  }
  const load = () => api("articles").then((r) => { ({ rows, maxMb } = r); fill(); }).catch(() => draw(h("h1", "Articles"), message(FAILED, true)));
  waiting("Articles");
  load();
  if (first) look(first);
  return (q) => {
    if (q) { reading = null; tab = "mine"; look(q); } else if (!edit && !busy && !reading) load();
  };
}

// -- tekstversies vergelijken ----------------------------------------------------
function compare(first) {
  const CHOICES = [["etexts", "eTexts correct"], ["sarit", "SARIT correct"], ["variant", "Genuine variant"]];
  const KIND = { gelijk: "✓ No difference, except possibly in spelling or punctuation.", "alleen eTexts": "Only in eTexts.", "alleen SARIT": "Only in SARIT.",
    "anders ingedeeld": "This text is in both versions, but is divided over the verses differently." };
  let toc = null, data = null, all = false, error = null;
  const notes = {}; // id -> tekst van een open notitieveld
  const differs = (r) => r.kind !== "gelijk" && r.kind !== "colofon";
  main.className = "wide";

  async function get(path) {
    try { data = await api(path); error = null; } catch { error = FAILED; }
    fill();
    scrollTo(0, 0);
  }
  const verse = (id) => get(`compare/verse?id=${encodeURIComponent(id)}`);
  function go(work, section, chapter) {
    const parts = toc[work].sections, part = parts.find(([s]) => s === section) || parts[0];
    return get(`compare/chapter?work=${work}&section=${part[0]}&chapter=${part[2].includes(chapter) ? chapter : part[2][0]}`);
  }
  async function choose(r, choice, note) {
    try {
      const res = await api("compare/choice", { id: r.id, choice, note });
      error = res.error || null;
      if (!res.error) { r.chosen = choice ? { choice, note } : null; delete notes[r.id]; }
    } catch { error = FAILED; }
    fill();
  }
  const column = (name, ref, parts, extra) => h("div", h("p.small", name + (ref ? ` · ${ref}` : "")),
    parts.length ? h("p.serif", parts.map(([t, other]) => other ? h("mark", t) : t)) : h("p.small", h("em", "(not present)")), extra && h("p.small", h("em", extra)));
  function row(r) {
    const k = r.chosen, open = r.id in notes;
    return h("div.item", h("div.columns", column("eTexts", r.eRef, r.e), column("SARIT", r.sRef, r.s, r.sNote)), KIND[r.kind] && h("p.small", KIND[r.kind]),
      differs(r) && h("div.row", CHOICES.map(([id, label]) => button((k?.choice === id ? "✓ " : "") + label, () => choose(r, k?.choice === id ? "" : id, k?.note || ""), { "aria-pressed": String(k?.choice === id) })),
        k && !open && plain(k.note ? "✏️ note" : "+ note", () => { notes[r.id] = k.note || ""; fill(); })),
      k?.note && !open && h("p.small", `Note: ${k.note}`),
      k && open && [h("textarea", { rows: 2, placeholder: "Why do you choose this?", value: notes[r.id], oninput: (e) => { notes[r.id] = e.target.value; } }),
        h("div.row", button("Save note", () => choose(r, k.choice, notes[r.id].trim())))]);
  }
  function pickers() {
    const { work, section, chapter } = data, parts = toc[work].sections;
    const every = parts.flatMap(([s, , cs]) => cs.map((c) => [s, c])), now = every.findIndex(([s, c]) => s === section && c === chapter);
    const select = (label, value, options, change) => h("select", { "aria-label": label, value, onchange: (e) => change(e.target.value) }, options.map(([v, t]) => h("option", { value: v }, t)));
    return h("div.row", select("Text", work, Object.entries(toc).map(([w, t]) => [w, t.title]), (w) => go(w)),
      select("Section", section, parts.map(([s, name]) => [s, name]), (s) => go(work, Number(s))),
      select("Chapter", chapter, parts.find(([s]) => s === section)[2].map((c) => [c, `chapter ${c}`]), (c) => go(work, section, Number(c))),
      button("← previous", () => go(work, ...every[now - 1]), { disabled: now <= 0 }), button("next →", () => go(work, ...every[now + 1]), { disabled: now >= every.length - 1 }));
  }
  function fill() {
    const title = h("h1", "Compare text versions");
    if (!data) { draw(title, error && message(error, true)); return; }
    const one = data.mode === "vers", different = data.rows.filter(differs), seen = one || all ? data.rows : different;
    draw(title, h("p.lead", "The Sanskrit of eTexts, which VaidyaBot uses, next to that of SARIT. Highlighted means different letters; word division, punctuation and the spelling of nasals are ignored. Your choice is saved, but does not change the text itself."),
      one ? h("div.row", button("← back to the chat", () => parent.vaidyaOpen?.("chat")), button("Compare the whole chapter", () => go(data.work, data.section, data.chapter))) : pickers(),
      !one && h("div.row", h("span", `${different.length} of ${data.rows.length} passages differ; ${different.filter((r) => r.chosen).length} reviewed`),
        h("label.inline", h("input", { type: "checkbox", checked: all, onchange: (e) => { all = e.target.checked; fill(); } }), "also show identical passages")),
      seen.length ? seen.map(row) : h("p", "No differences in this chapter."), error && message(error, true));
  }
  waiting("Compare text versions");
  api("compare/toc").then((t) => { toc = t; return first ? verse(first) : go(Object.keys(t)[0]); }).catch(() => { error = FAILED; fill(); });
  return (id) => { if (id && toc) verse(id); }; // zonder vers: laat het hoofdstuk staan waar het stond
}

// -- OpenRouter-sleutel ----------------------------------------------------------
function key() {
  const RESULT = { ok: ["Your key works and has been saved. You can ask your question in the chat now."], unchecked: ["Your key has been saved, but it could not be checked: there is no connection to OpenRouter at the moment."],
    invalid: ["OpenRouter does not accept this key, so it was not saved. Copy the whole key again, or make a new one.", true], format: ["This does not look like an OpenRouter key. It starts with sk-or-. Copy the whole key and try again.", true] };
  let hasKey = false, note = null, busy = false;
  const input = h("input", { type: "password", autocomplete: "off", "aria-label": "OpenRouter key", placeholder: "sk-or-…", onkeydown: (e) => e.key === "Enter" && save() });
  async function save() {
    if (!input.value.trim() || busy) return;
    busy = true;
    fill();
    try {
      const r = await api("key", { key: input.value.trim() });
      ({ hasKey } = r);
      note = RESULT[r.result];
      if (!note[1]) input.value = "";
    } catch { note = [FAILED, true]; }
    busy = false;
    fill();
  }
  const link = (path, text) => h("a", { href: `https://openrouter.ai${path}`, target: "_blank", rel: "noreferrer" }, text);
  const fill = () => draw(h("h1", "Your OpenRouter key"),
    h("p.lead", hasKey ? "A key is already saved. Paste a new one to replace it." : "VaidyaBot needs a key to answer questions online. You only have to do this once."),
    h("ol", h("li", "Sign in or make an account on ", link("", "openrouter.ai"), "."), h("li", "Add some credit: ", link("/settings/credits", "Credits"), "."), h("li", "Make a key: ", link("/settings/keys", "Keys"), ". Copy it and paste it here.")),
    h("div.row", h("div", { style: "flex: 1 1 260px" }, input), button(busy ? "Checking…" : "Save", save, { disabled: busy }, ".main")),
    h("p.small", "The key stays on this computer, in your folder “VaidyaBot data”. Never share it with anyone."), note && message(...note));
  const load = () => api("key").then((r) => { ({ hasKey } = r); fill(); }).catch(() => draw(h("h1", "Your OpenRouter key"), message(FAILED, true)));
  waiting("Your OpenRouter key");
  load();
  return () => { note = null; if (!busy) load(); };
}

// -- feedback naar Tess: pas na toestemming ----------------------------------------
function share() {
  const WRONG = { name: "Fill in your name first.", format: "This does not look like the right key. It starts with github_pat_. Copy the whole key and try again.",
    key: "GitHub does not accept this key. It may have expired. Ask Tess for a new one.", access: "This key does not give access to the place where the feedback goes. Ask Tess for a new one.",
    public: "Nothing was sent: the place where the feedback goes is not private. Please tell Tess.", offline: "There is no connection to GitHub at the moment. VaidyaBot will try again the next time you start a chat.",
    failed: "Sending did not work. VaidyaBot will try again the next time you start a chat." };
  let now = null, note = null, busy = false;
  const name = h("input", { type: "text", autocomplete: "name" }), key = h("input", { type: "password", autocomplete: "off", placeholder: "github_pat_…" });
  const agree = h("input", { type: "checkbox", id: "agree", onchange: () => fill() });
  async function act(body, done) {
    if (busy) return;
    busy = true; note = null;
    fill();
    try {
      now = await api("share", body);
      const wrong = now.result !== "ok" ? now.result : body.do === "off" ? null : now.error;
      note = wrong ? [WRONG[wrong] || FAILED, true] : [done];
      if (now.result === "ok") { key.value = ""; agree.checked = false; }
    } catch { note = [FAILED, true]; }
    busy = false;
    fill();
  }
  const date = (s) => new Date(s).toLocaleString("en-GB", { dateStyle: "long", timeStyle: "short" });
  const what = () => [
    h("p", h("b", "This is sent:")),
    h("ul", h("li", "your corrections of translations and Sanskrit, and your choices between text versions"), h("li", "references you reported as wrong"),
      h("li", "👍 and 👎 at the sources, with the question you asked"), h("li", "your notes, with the question they belong to"), h("li", "your changes to the glossary")),
    h("p", h("b", "This always stays on your computer:"), " your conversations, your articles and your OpenRouter key."),
    h("p.small", "It goes to a private page on GitHub that only Tess, and people Tess gives access, can open. GitHub is an American service. What has been sent stays in its history, also if you delete it here later.")];
  const fill = () => draw(h("h1", "Send feedback to Tess"), ...(now.on ? [
    h("p.lead", `Sending is on, in the name of ${now.name}. VaidyaBot sends what is new once a day, when you start a chat.`),
    h("p", now.last ? `Last sent: ${date(now.last)}. ` : "Nothing has been sent yet. ", now.waiting ? `${now.waiting} new since then.` : now.last && "Nothing new since then."),
    now.error && !note && message(WRONG[now.error] || FAILED, true),
    h("div.row", button(busy ? "Sending…" : "Send now", () => act({ do: "send" }, "Everything has been sent."), { disabled: busy }, ".main"),
      button("Turn off", () => act({ do: "off" }, "Sending is off. Nothing more will be sent."), { disabled: busy })),
    note && message(...note), what(),
    (now.error === "key" || now.error === "access") && [field("New key from Tess", key), h("div.row", button("Save the new key", () => act({ do: "on", name: now.name, key: key.value, agree: true }, "The key works and everything has been sent."), { disabled: busy }))],
  ] : [
    h("p.lead", "Your corrections help to improve VaidyaBot. If you agree, VaidyaBot sends them to Tess once a day. Nothing is sent until you turn this on."),
    what(), field("Your name", name), !now.hasKey && field("Key from Tess", key, "(you only need this once)"),
    h("div.row", agree, h("label", { for: "agree", style: "margin: 0; font-weight: normal" }, "I agree that the items above are sent to Tess. I can turn this off at any time.")),
    h("div.row", button(busy ? "Checking…" : "Turn on", () => act({ do: "on", name: name.value, key: key.value, agree: agree.checked }, "Sending is on, and everything so far has been sent."), { disabled: busy || !agree.checked }, ".main")),
    note && message(...note)]));
  const load = () => api("share").then((r) => { now = r; if (!name.value) name.value = r.name; fill(); }).catch(() => draw(h("h1", "Send feedback to Tess"), message(FAILED, true)));
  waiting("Send feedback to Tess");
  load();
  return () => { note = null; if (!busy) load(); };
}

const refresh = { glossary, notes: noteList, articles, compare, share, key }[PAGE]?.(FIRST);
addEventListener("message", (e) => { if (e.origin === location.origin && e.data?.vb === "show") refresh?.(e.data.detail); });
