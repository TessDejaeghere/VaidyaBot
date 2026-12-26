// Het menu links: Chat, Glossary, My notes, … Een pagina ligt als apart venster óver het gesprek (zie app/pages.py). Het gesprek wordt nooit
// verlaten: het staat er na terugkeer nog precies zo, ook als er intussen een antwoord geschreven is.
(() => {
  const LABELS = {
    chat: ["💬", "Chat"], glossary: ["📖", "Glossary"], notes: ["📝", "My notes"], articles: ["📚", "Articles"],
    compare: ["🔍", "Compare text versions"], key: ["🔑", "OpenRouter key"],
  };
  let items = null, current = "chat", nav = null, box = null;
  const frames = {}; // elke pagina blijft bestaan zodra ze geopend is, zodat halve invoer bewaard blijft

  const place = () => {
    const header = document.getElementById("header");
    if (!box || !header) return;
    const r = header.getBoundingClientRect();
    box.style.left = `${r.left}px`;
    box.style.top = `${r.bottom}px`;
  };

  const mark = () => nav?.querySelectorAll("button").forEach((b) => {
    if (b.dataset.page === current) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });

  function show(page, detail) {
    current = page;
    mark();
    if (page === "chat") {
      if (box) box.hidden = true;
      return;
    }
    if (!box) {
      box = document.createElement("div");
      box.id = "vb-pages";
      document.body.append(box);
    }
    box.hidden = false;
    place();
    Object.entries(frames).forEach(([k, f]) => { f.hidden = k !== page; });
    if (!frames[page]) {
      const f = document.createElement("iframe");
      f.title = LABELS[page][1];
      f.src = `/vb/page#${page}${detail ? `:${encodeURIComponent(detail)}` : ""}`;
      frames[page] = f;
      box.append(f);
    } else {
      frames[page].contentWindow.postMessage({ vb: "show", detail: detail || null }, location.origin);
    }
    frames[page].focus();
  }
  window.vaidyaOpen = show; // ook voor het bronpaneel ("compare") en de pagina's zelf

  function build() {
    nav = document.createElement("nav");
    nav.id = "vb-nav";
    nav.setAttribute("aria-label", "Pages");
    ["chat", ...items].forEach((page) => {
      const b = document.createElement("button"), icon = document.createElement("span");
      b.type = "button";
      b.dataset.page = page;
      icon.textContent = LABELS[page][0];
      icon.setAttribute("aria-hidden", "true");
      b.append(icon, LABELS[page][1]);
      b.addEventListener("click", () => show(page));
      nav.append(b);
    });
    mark();
  }

  // Chainlit tekent de zijbalk soms opnieuw; dan zetten we het menu terug
  function ensure() {
    const list = document.querySelector('[data-sidebar="sidebar"] [data-sidebar="content"]');
    if (!items || !list) return;
    if (!nav) build();
    if (nav.nextElementSibling !== list) list.before(nav);
    const header = document.getElementById("header");
    if (header && header !== ensure.header) {
      ensure.header = header;
      sizes.disconnect();
      sizes.observe(header);
      place();
    }
  }
  const sizes = new ResizeObserver(place);
  addEventListener("resize", place);

  // meteen, niet pas bij het volgende beeld: bij een nieuw gesprek bouwt Chainlit de hele zijbalk opnieuw en zou een klik verloren gaan
  new MutationObserver(ensure).observe(document.body, { childList: true, subtree: true });

  // een ander of nieuw gesprek kiezen brengt je terug naar de chat
  document.addEventListener("click", (e) => {
    if (current !== "chat" && e.target.closest('#thread-history a, #new-chat-button')) show("chat");
  }, true);

  let tries = 0;
  async function load() { // vóór het aanmelden geeft de server nog geen menu
    try {
      const r = await fetch("/vb/menu");
      if (r.ok) { items = await r.json(); ensure(); return; }
    } catch { /* server start nog */ }
    if (tries++ < 600) setTimeout(load, tries < 20 ? 500 : 3000);
  }
  load();
})();
