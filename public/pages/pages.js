// De pagina's uit het menu links. Het adres zegt welke: /vb/page#glossary, #notes, #articles, #compare of #key. Gegevens: app/pages.py.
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

function glossary() {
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
    rows = r.rows;
    draw(h("h1", "Glossary"), h("p.lead", "If your question contains one of these terms or its meaning, VaidyaBot also searches the texts for the Sanskrit term and its spellings."),
      h("div.row", h("div", { style: "flex: 1 1 240px" }, search), button("➕ New term", () => open(null), {}, ".main")), filters, newForm, list, foot);
    fill();
  }).catch(() => draw(h("h1", "Glossary"), message(FAILED, true)));
  return () => {};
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
function articles() {
  let rows = [], hasKey = true, maxMb = 50, edit = null, sure = null, log = [], busy = false, reading = null;
  let tab = "mine", all = null; // all = aantal werken dat al in VaidyaBot zit
  const works = literature((n) => { if (n !== all) { all = n; if (!reading) fill(); } });
  const tabs = () => h("div.tabs", [["mine", `My articles (${rows.length})`], ["known", `Already in VaidyaBot${all === null ? "" : ` (${all.toLocaleString("en")})`}`]]
    .map(([k, label]) => button(label, () => { tab = k; fill(); }, { "aria-pressed": String(tab === k) })));
  const picker = h("input", { type: "file", accept: "application/pdf,.pdf", multiple: true, hidden: true, onchange: () => { add([...picker.files]); picker.value = ""; } });

  async function add(files) {
    if (busy || !files.length) return;
    busy = true;
    log = [];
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
    return h("div.item", h("p", h("span.term", a.author || "Author unknown"), a.year ? ` (${a.year})` : "", `. ${a.title}`), h("p.small", `${a.file}, ${a.pages} pages`),
      h("div.tools", plain("📄 open", () => { reading = a; fill(); }), plain("✏️ edit", () => { edit = { id: a.id, author: a.author, year: a.year, title: a.title }; fill(); }),
        sure === a.id ? [button("Delete this article from VaidyaBot?", () => change({ do: "delete", id: a.id }), {}, ".plain.danger"), plain("Cancel", () => { sure = null; fill(); })]
          : plain("🗑 delete", () => { sure = a.id; fill(); })));
  }
  function fill() {
    main.className = reading ? "full" : "";
    if (reading) {
      draw(h("div.row", button("← My articles", () => { reading = null; fill(); }), h("span.small", reading.title)), h("iframe", { src: `/vb/articles/${reading.id}/pdf`, title: reading.title }));
      return;
    }
    if (tab === "known") { draw(h("h1", "Articles"), tabs(), works); return; }
    draw(h("h1", "Articles"), tabs(), h("p.lead", "Add research articles as PDF. If they say something about your question, you get a separate part “What scholars say” below the answer, with author and page."),
      hasKey ? h("div.row", button(busy ? "Reading…" : "➕ Add a PDF", () => picker.click(), { disabled: busy }, ".main"))
        : h("p", "To make articles searchable, VaidyaBot first needs your key. ", button("🔑 OpenRouter key", () => parent.vaidyaOpen?.("key"))),
      h("p.small", "The PDF stays on this computer. To make it searchable, its text is sent once to the online service (OpenRouter), and with a question the fitting fragments are sent along. Only add articles that you may use in this way."),
      h("div", { role: "status" }, log.map(([t, bad]) => h(`p${bad ? ".error" : ""}`, t)),
        !busy && log.some(([, bad]) => !bad) && h("p", "Please check author, year and title below, and correct them where needed.")),
      rows.length ? rows.map(item) : h("p", "You have no articles yet."), picker);
  }
  const load = () => api("articles").then((r) => { ({ rows, hasKey, maxMb } = r); fill(); }).catch(() => draw(h("h1", "Articles"), message(FAILED, true)));
  waiting("Articles");
  load();
  return () => { if (!edit && !busy && !reading) load(); };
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

const refresh = { glossary, notes: noteList, articles, compare, key }[PAGE]?.(FIRST);
addEventListener("message", (e) => { if (e.origin === location.origin && e.data?.vb === "show") refresh?.(e.data.detail); });
