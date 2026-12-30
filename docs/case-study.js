/* Case study interactions. The page is complete without this file: the search field submits to the portfolio's
   search page, the contents list shows in the page, and notes are plain <details>.
   Every animation asks still() first, so a reader who prefers reduced motion gets the end state at once. */
(() => {
  "use strict";
  const $ = (selector, from = document) => from.querySelector(selector);
  const $$ = (selector, from = document) => [...from.querySelectorAll(selector)];
  const root = document.documentElement;
  const main = $("main");
  const still = () => matchMedia("(prefers-reduced-motion: reduce), (forced-colors: active)").matches;
  const EASE = "cubic-bezier(.2, .7, .2, 1)";
  const SETTLE = "cubic-bezier(.3, 1.35, .45, 1)";
  const clamp = (x, low = 0, high = 1) => Math.min(high, Math.max(low, x));

  const make = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  };
  // Position in a staggered group; the stylesheet turns --i into a delay.
  const stagger = (nodes) => nodes.forEach((node, i) => node.style.setProperty("--i", i));

  /* ---------- Text morph ----------
     Letters the old and new text share glide to their new places; the rest lift out and settle in. */
  const shared = (a, b) => { // longest common subsequence: index in b -> index in a
    const size = Array.from({ length: a.length + 1 }, () => new Array(b.length + 1).fill(0));
    for (let i = a.length - 1; i >= 0; i--) {
      for (let j = b.length - 1; j >= 0; j--) {
        size[i][j] = a[i] === b[j] ? size[i + 1][j + 1] + 1 : Math.max(size[i + 1][j], size[i][j + 1]);
      }
    }
    const pairs = new Map();
    for (let i = 0, j = 0; i < a.length && j < b.length;) {
      if (a[i] === b[j]) pairs.set(j++, i++);
      else if (size[i + 1][j] >= size[i][j + 1]) i++;
      else j++;
    }
    return pairs;
  };
  const morphs = new WeakMap(); // element -> { text, stop }

  function morph(element, text) {
    const before = morphs.get(element);
    const old = before ? before.text : element.textContent;
    if (old === text) return;
    if (before) before.stop();
    morphs.delete(element);
    element.textContent = text;
    if (!old || !text || still() || !element.offsetWidth) return;

    const letters = (string, className) => [...string].map((letter) => {
      const span = make("span", className, letter);
      span.setAttribute("aria-hidden", "true");
      return span;
    });
    element.classList.add("morph");
    const from = letters(old);
    element.replaceChildren(...from);
    const oldWidth = element.offsetWidth;
    const oldLeft = from.map((span) => span.offsetLeft);
    const to = letters(text);
    element.replaceChildren(make("span", "sr-only", text), ...to);
    const newWidth = element.offsetWidth;
    const pairs = shared([...old], [...text]);
    const kept = new Set(pairs.values());

    const running = [element.animate([{ width: `${oldWidth}px` }, { width: `${newWidth}px` }], { duration: 320, easing: EASE })];
    to.forEach((span, j) => {
      running.push(pairs.has(j)
        ? span.animate([{ transform: `translateX(${oldLeft[pairs.get(j)] - span.offsetLeft}px)` }, { transform: "none" }], { duration: 320, easing: EASE })
        : span.animate([{ opacity: 0, transform: "translateY(.5em)", filter: "blur(3px)" }, { opacity: 1, transform: "none", filter: "none" }],
          { duration: 280, delay: 60 + j * 8, easing: SETTLE, fill: "backwards" }));
    });
    letters(old, "morph-old").forEach((span, i) => {
      if (kept.has(i)) return;
      span.style.left = `${oldLeft[i]}px`;
      element.append(span);
      running.push(span.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(-.5em)", filter: "blur(3px)" }], { duration: 180, easing: "ease-in", fill: "forwards" }));
    });
    const settle = () => { element.classList.remove("morph"); element.textContent = text; morphs.delete(element); };
    morphs.set(element, { text, stop() { running.forEach((animation) => animation.cancel()); settle(); } });
    Promise.all(running.map((animation) => animation.finished)).then(settle, () => {}); // rejected when stopped
  }

  /* ---------- Edge glow ---------- */
  addEventListener("pointermove", (event) => {
    const at = event.target.closest?.(".stats, .glow");
    if (!at) return;
    for (const tile of at.matches(".stats") || at.closest(".stats") ? $$(".stats .glow") : [at]) {
      const box = tile.getBoundingClientRect();
      tile.style.setProperty("--mx", `${Math.round(event.clientX - box.left)}px`);
      tile.style.setProperty("--my", `${Math.round(event.clientY - box.top)}px`);
    }
  }, { passive: true });

  /* ---------- Theme ---------- */
  const themeButton = $(".theme-toggle");
  const theme = () => root.dataset.theme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const showTheme = () => {
    themeButton.dataset.mode = theme();
    themeButton.setAttribute("aria-label", `Switch to ${theme() === "dark" ? "light" : "dark"} theme`);
  };
  themeButton.hidden = false;
  showTheme();
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", showTheme);
  let themeTimer;
  themeButton.addEventListener("click", () => {
    const next = theme() === "dark" ? "light" : "dark";
    root.classList.add("theme-switching");
    clearTimeout(themeTimer);
    themeTimer = setTimeout(() => root.classList.remove("theme-switching"), 320);
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch { /* storage blocked: the choice lasts for this visit */ }
    showTheme();
  });
  // The portfolio shares the key, so a choice made there in another tab applies here at once.
  addEventListener("storage", (event) => {
    if (event.key !== "theme" || !["light", "dark"].includes(event.newValue)) return;
    root.dataset.theme = event.newValue;
    showTheme();
  });

  /* ---------- Menus: the site links on phones, and the section list ---------- */
  function menu(button, list, onChange) {
    const set = (open) => {
      button.setAttribute("aria-expanded", open);
      list.classList.toggle("is-open", open);
      onChange?.(open);
    };
    const isOpen = () => button.getAttribute("aria-expanded") === "true";
    button.addEventListener("click", () => set(!isOpen()));
    document.addEventListener("click", (event) => {
      if (isOpen() && !button.contains(event.target) && !list.contains(event.target)) set(false);
    });
    for (const part of [button, list]) {
      part.addEventListener("keydown", (event) => {
        if (event.key === "Escape" && isOpen()) { set(false); button.focus(); }
      });
      part.addEventListener("focusout", (event) => {
        const next = event.relatedTarget;
        if (next && !button.contains(next) && !list.contains(next)) set(false);
      });
    }
    return set;
  }
  const siteNav = $(".site-nav");
  const siteLinks = $("#site-links");
  const menuButton = $(".menu-toggle");
  stagger($$("li", siteLinks));
  menuButton.hidden = false;
  const setSiteMenu = menu(menuButton, siteLinks, (open) => menuButton.setAttribute("aria-label", open ? "Close site menu" : "Site menu"));

  /* ---------- Sections: index, contents list, dock ---------- */
  const titleOf = new Map($$(":is(h2, h3, h4)[id]:not(#toc-title)", main).map((heading) => [heading, heading.textContent.trim()]));
  const headings = [...titleOf.keys()];
  const chapters = headings.filter((heading) => heading.tagName === "H2");

  // The text between one heading and the next, for search.
  const sections = (() => {
    const found = [];
    let chapter = "";
    let current = null;
    const walker = document.createTreeWalker(main, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      if (titleOf.has(node)) {
        const title = titleOf.get(node);
        if (node.tagName === "H2") chapter = title;
        current = { id: node.id, heading: node, title, chapter: chapter === title ? "" : chapter, text: "" };
        found.push(current);
      } else if (current && node.nodeType === Node.TEXT_NODE && !current.heading.contains(node) && !node.parentElement.closest("svg, button, .note-state")) {
        // A cell or block that starts here must not run into the word before it.
        current.text += (node.parentElement.closest("td, th, summary") ? " " : "") + node.nodeValue;
      }
    }
    found.forEach((section) => { section.text = section.text.replace(/\s+/g, " ").trim(); });
    return found;
  })();

  function goTo(section) {
    if (location.hash === `#${section.id}`) section.heading.scrollIntoView();
    else location.hash = section.id;
    section.heading.tabIndex = -1;
    section.heading.focus({ preventScroll: true });
    section.heading.classList.remove("is-found");
    void section.heading.offsetWidth; // restart the underline
    section.heading.classList.add("is-found");
  }

  const contents = $("#TOC");
  const tocLinks = contents ? $$("a", contents) : [];
  const mark = make("li", "toc-mark"); // a list holds only list items
  mark.setAttribute("aria-hidden", "true");
  if (contents) {
    $$("ul", contents).forEach((list) => stagger([...list.children]));
    $("ul", contents)?.append(mark);
  }
  const dock = $(".dock");
  const dockButton = $(".dock-btn", dock);
  const dockLabel = $(".dock-label", dock);
  const dockMenu = $(".dock-menu", dock);
  for (const chapter of chapters) {
    const item = make("li");
    const link = make("a", "", titleOf.get(chapter));
    link.href = `#${chapter.id}`;
    item.append(link);
    dockMenu.append(item);
  }
  stagger([...dockMenu.children].reverse()); // the item nearest the button moves first
  dock.hidden = !chapters.length;
  const setDockMenu = menu(dockButton, dockMenu);
  dockMenu.addEventListener("click", (event) => { if (event.target.closest("a")) setDockMenu(false); });

  // The marker crawls between entries: it stretches to cover both, then gathers itself at the new one.
  let markAt = null;
  function moveMark(link) {
    if (!mark.isConnected || !link || !link.offsetParent) return;
    const list = mark.parentElement;
    const top = link.getBoundingClientRect().top - list.getBoundingClientRect().top;
    const to = { top, height: link.offsetHeight };
    const shape = ({ top: y, height }) => `translateY(${y}px) scaleY(${height})`;
    mark.style.transform = shape(to);
    if (markAt && markAt.top !== to.top && !still()) {
      const y = Math.min(markAt.top, to.top);
      const both = { top: y, height: Math.max(markAt.top + markAt.height, to.top + to.height) - y };
      mark.animate([{ transform: shape(markAt), easing: "ease-in" }, { transform: shape(both), easing: EASE, offset: .4 }, { transform: shape(to) }], { duration: 380 });
    }
    markAt = to;
  }

  const header = $(".site-header");
  let currentId = null;
  function onScroll() {
    header.classList.toggle("is-scrolled", scrollY > 8);
    if (!headings.length) return;
    const atEnd = innerHeight + scrollY >= root.scrollHeight - 4;
    const passed = atEnd ? headings : headings.filter((heading) => heading.getBoundingClientRect().top < 140);
    const chapter = passed.findLast((heading) => heading.tagName === "H2");
    dock.classList.toggle("is-away", !chapter);
    if (!chapter) setDockMenuIfOpen(false);
    dockButton.style.setProperty("--read", clamp(scrollY / (root.scrollHeight - innerHeight)).toFixed(3));
    const inContents = (heading) => tocLinks.find((link) => link.hash === `#${CSS.escape(heading.id)}` || decodeURIComponent(link.hash) === `#${heading.id}`);
    const heading = passed.findLast((h) => inContents(h)) || headings[0];
    const id = heading.id;
    if (id === currentId) return;
    currentId = id;
    const link = inContents(heading);
    tocLinks.forEach((other) => other === link ? other.setAttribute("aria-current", "true") : other.removeAttribute("aria-current"));
    const branch = link?.closest("#TOC > ul > li");
    $$("#TOC > ul > li:not(.toc-mark)").forEach((item) => item.classList.toggle("is-here", item === branch));
    moveMark(link);
    if (chapter) {
      morph(dockLabel, titleOf.get(chapter));
      $$("a", dockMenu).forEach((a) => a.hash === `#${chapter.id}` ? a.setAttribute("aria-current", "true") : a.removeAttribute("aria-current"));
    }
  }
  const setDockMenuIfOpen = (open) => { if (dockButton.getAttribute("aria-expanded") === "true") setDockMenu(open); };
  let scrollFrame = 0;
  const queueScroll = () => { scrollFrame ||= requestAnimationFrame(() => { scrollFrame = 0; onScroll(); }); };
  addEventListener("scroll", queueScroll, { passive: true });
  addEventListener("resize", () => { currentId = null; markAt = null; queueScroll(); });
  onScroll();
  document.fonts?.ready.then(() => { currentId = null; markAt = null; queueScroll(); });

  /* ---------- Search ---------- */
  const search = $(".search");
  const glass = $(".search-glass", search);
  const input = $("input", search);
  const closeButton = $(".search-close", search);
  const panel = $(".search-panel", search);
  const status = $(".search-status", search);
  const results = $(".search-results", search);
  const isSearching = () => search.classList.contains("is-open");
  let options = []; // { key, item, run }
  let active = -1;

  glass.type = "button";
  glass.setAttribute("aria-label", "Search this case study");
  glass.setAttribute("aria-expanded", "false");
  glass.title = "Search (press /)";
  input.placeholder = "Search this case study"; // without JavaScript the field searches the portfolio
  input.setAttribute("aria-label", input.placeholder);
  for (const [name, value] of Object.entries({ role: "combobox", "aria-autocomplete": "list", "aria-controls": "search-results", "aria-expanded": "false" })) input.setAttribute(name, value);

  function setSearch(open) {
    if (open === isSearching()) { if (open) input.select(); return; }
    search.classList.toggle("is-open", open);
    siteNav.classList.toggle("is-searching", open);
    glass.setAttribute("aria-expanded", open);
    closeButton.hidden = !open;
    if (open) {
      setSiteMenu(false);
      setDockMenu(false);
      input.focus({ preventScroll: true });
      if (!still()) { // anticipation: the pill gathers itself before it grows
        $(".search-pill", search).animate([{ transform: "none" }, { transform: "scale(1.08, .88)", offset: .4 }, { transform: "none" }], { duration: 200, easing: "ease-out" });
      }
    } else {
      input.value = "";
      showResults("");
    }
  }

  const tokensOf = (query) => query.toLowerCase().split(/\s+/).filter((token) => token.length > 1);
  // Same weights as the portfolio's search: a title match counts most, and every word must match somewhere.
  function find(tokens) {
    return sections.map((section) => {
      const title = section.title.toLowerCase();
      const text = section.text.toLowerCase();
      let score = 0;
      for (const token of tokens) {
        const hit = (title.includes(token) ? 8 : 0) + (section.chapter.toLowerCase().includes(token) ? 2 : 0) + (text.includes(token) ? 1 : 0);
        if (!hit) return null;
        score += hit;
      }
      return { section, score };
    }).filter(Boolean).sort((a, b) => b.score - a.score).map(({ section }) => section);
  }
  // Text with each matched word in <mark>, built as nodes so page text is never parsed as HTML.
  function marked(text, tokens) {
    const pattern = new RegExp(`(${tokens.map((token) => token.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "gi");
    return text.split(pattern).map((part, i) => i % 2 ? make("mark", "", part) : part);
  }
  function snippet(text, tokens) {
    const at = Math.max(0, ...tokens.map((token) => text.toLowerCase().indexOf(token)));
    let start = Math.max(0, at - 40);
    if (start) start = text.indexOf(" ", start) + 1;
    return (start ? "…" : "") + text.slice(start, start + 120).trim() + (start + 120 < text.length ? "…" : "");
  }

  function setActive(index) {
    active = index;
    options.forEach(({ item }, i) => item.setAttribute("aria-selected", i === index));
    if (index < 0) input.removeAttribute("aria-activedescendant");
    else {
      input.setAttribute("aria-activedescendant", options[index].item.id);
      options[index].item.scrollIntoView({ block: "nearest", behavior: "instant" });
    }
  }

  function showResults(query) {
    const tokens = tokensOf(query);
    const show = tokens.length > 0;
    const wasShown = !panel.hidden;
    panel.hidden = !show;
    input.setAttribute("aria-expanded", show);
    if (!show) { options = []; results.replaceChildren(); status.textContent = ""; setActive(-1); return; }

    const hits = find(tokens);
    const known = new Map(options.map((option) => [option.key, option.item]));
    const option = (key, run, fill) => {
      const item = known.get(key) || make("li", "is-new");
      if (known.has(key)) item.classList.remove("is-new"); // a result that stays does not replay its entrance
      item.id = `hit-${key}`;
      item.setAttribute("role", "option");
      item.replaceChildren(...fill);
      return { key, item, run };
    };
    options = hits.slice(0, 7).map((section) => {
      const title = make("span", "hit-title");
      title.append(...marked(section.title, tokens));
      if (section.chapter) title.append(make("span", "hit-where", ` · ${section.chapter}`));
      const text = make("span", "hit-text");
      text.append(...marked(snippet(section.text, tokens), tokens));
      return option(section.id, () => { setSearch(false); goTo(section); }, [title, text]);
    });
    const all = option("all", () => { location.href = `${search.action}?q=${encodeURIComponent(query.trim())}`; }, [`Search the whole portfolio for “${query.trim()}”`]);
    all.item.classList.add("hit-all");
    options.push(all);
    results.replaceChildren(...options.map(({ item }) => item));
    stagger(options.map(({ item }) => item).filter((item) => item.classList.contains("is-new")));
    const count = hits.length ? `${hits.length} ${hits.length === 1 ? "section matches" : "sections match"}` : "No section matches";
    if (wasShown) morph(status, count);
    else status.textContent = count;
    setActive(0);
  }

  glass.addEventListener("click", () => isSearching() ? options[active]?.run() ?? input.focus() : setSearch(true));
  closeButton.addEventListener("click", () => { setSearch(false); glass.focus(); });
  input.addEventListener("input", () => showResults(input.value));
  search.addEventListener("submit", (event) => { event.preventDefault(); options[active]?.run(); });
  search.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && isSearching()) { event.preventDefault(); setSearch(false); glass.focus(); }
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step && options.length) { event.preventDefault(); setActive((active + step + options.length) % options.length); }
  });
  results.addEventListener("pointerdown", (event) => event.preventDefault()); // keep focus in the field
  results.addEventListener("click", (event) => options.find(({ item }) => item.contains(event.target))?.run());
  search.addEventListener("focusout", (event) => { if (event.relatedTarget && !search.contains(event.relatedTarget)) setSearch(false); });
  document.addEventListener("pointerdown", (event) => { if (isSearching() && !search.contains(event.target)) setSearch(false); });
  document.addEventListener("keydown", (event) => {
    const typing = event.target.closest?.("input, textarea, select, [contenteditable]");
    const slash = event.key === "/" && !typing && !event.ctrlKey && !event.metaKey && !event.altKey;
    const palette = event.key.toLowerCase() === "k" && (event.metaKey || event.ctrlKey);
    if ((slash || palette) && !$(".lightbox").open) { event.preventDefault(); setSearch(true); }
  });

  /* ---------- Copy a link to a heading ---------- */
  const CHAIN = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><g class="c-link"><path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/></g><path class="c-tick" pathLength="1" d="m5 12.5 4.5 4.5L19 7.5"/></svg>';
  if (navigator.clipboard) {
    for (const heading of headings) {
      const button = make("button", "copy-link");
      const label = make("span", "", "");
      button.type = "button";
      button.innerHTML = CHAIN;
      button.append(label);
      button.setAttribute("aria-label", `Copy link to “${titleOf.get(heading)}”`);
      let timer;
      button.addEventListener("click", async () => {
        const url = new URL(location.href);
        url.hash = heading.id;
        let done = true;
        try { await navigator.clipboard.writeText(url.href); } catch { done = false; }
        clearTimeout(timer);
        button.classList.toggle("is-done", done);
        label.textContent = done ? "Copied" : "Couldn’t copy";
        announce(label.textContent);
        timer = setTimeout(() => { button.classList.remove("is-done"); label.textContent = ""; }, 1800);
      });
      heading.append(button);
    }
  }
  const live = make("p", "sr-only");
  live.setAttribute("role", "status");
  document.body.append(live);
  function announce(text) { live.textContent = ""; requestAnimationFrame(() => { live.textContent = text; }); }

  /* ---------- Wide tables ----------
     Keyboard users can scroll a table that is wider than its box. Tables that fit stay out of the tab order. */
  const tables = $$(".table-box");
  const measure = () => tables.forEach((box, i) => {
    if (box.scrollWidth > box.clientWidth) {
      box.tabIndex = 0;
      box.setAttribute("role", "region");
      box.setAttribute("aria-label", `Table ${i + 1} of ${tables.length}, scrolls sideways`);
    } else {
      ["tabindex", "role", "aria-label"].forEach((name) => box.removeAttribute(name));
    }
  });
  const sizes = new ResizeObserver(measure); // also runs when a note opens and its table gets a size
  tables.forEach((box) => sizes.observe(box));

  /* ---------- Page transitions ----------
     Leaving from further down the page, the title and drawing are out of sight; do not fly them in from there. */
  addEventListener("pageswap", (event) => {
    if (!event.viewTransition) return;
    $$("h1.page-title, .page-cover").forEach((part) => {
      if (part.getBoundingClientRect().bottom < 0) part.style.viewTransitionName = "none";
    });
  });

  /* ---------- Notes ---------- */
  $$(".note").forEach((note) => note.addEventListener("toggle", () => morph($(".note-state", note), note.open ? "Hide" : "Show")));

  /* ---------- Cover: calls travel the drawing's arcs ----------
     Three reads go out to their tools; the write goes to the last tool, on to the record, and waits for the person's
     yes before it lands in the audit trail. Plays once when the drawing is in view, and again on click. */
  (() => {
    const svg = $(".page-cover svg");
    if (!svg || !svg.animate) return;
    const arcs = $$(".cv-accent", svg); // three reads, the write, tool to record, record to person
    const dots = $$(".cv-dot, .cv-dotsoft", svg).filter((dot) => dot.getAttribute("cx") === "101");
    const trail = $$(".cv-dotsoft", svg).filter((dot) => dot.getAttribute("cx") === "290");
    const check = $(".cv-pulse", svg);
    if (arcs.length !== 6 || dots.length !== 4 || !check) return;
    let playing = false;

    // Follow a path at an eased pace. The token stretches with its speed and squashes as it lands.
    async function ride(path, duration, delay = 0) {
      const token = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      token.setAttribute("r", "3");
      token.setAttribute("class", "cv-token");
      svg.append(token);
      const length = path.getTotalLength();
      const STEPS = 28;
      const ease = (t) => t < .5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
      const frames = Array.from({ length: STEPS + 1 }, (_, i) => {
        const t = i / STEPS;
        const along = ease(t) * length;
        const at = path.getPointAtLength(along);
        const ahead = path.getPointAtLength(Math.min(length, along + .5));
        const behind = path.getPointAtLength(Math.max(0, along - .5));
        const angle = Math.atan2(ahead.y - behind.y, ahead.x - behind.x);
        const speed = Math.sin(Math.PI * t) ** 2;
        return { transform: `translate(${at.x}px, ${at.y}px) rotate(${angle}rad) scale(${1 + speed * .7}, ${1 - speed * .3})`, opacity: i ? 1 : 0 };
      });
      await token.animate(frames, { duration, delay, fill: "both" }).finished;
      await token.animate([{ transform: `${frames.at(-1).transform} scale(.6, 1.5)`, opacity: 1 }, { transform: `${frames.at(-1).transform} scale(0)`, opacity: 0 }], { duration: 140 }).finished;
      token.remove();
    }
    const pop = (node, scale) => {
      node.style.transformBox = "fill-box";
      node.style.transformOrigin = "50% 50%";
      return node.animate([{ transform: "none" }, { transform: "scale(.8)", offset: .2 }, { transform: `scale(${scale})`, offset: .5 }, { transform: "scale(.95)", offset: .75 }, { transform: "none" }], { duration: 420, easing: "ease-out" }).finished;
    };
    async function play() {
      if (playing || still()) return;
      playing = true;
      await Promise.all([0, 1, 2].map((i) => ride(arcs[i], 700, i * 130).then(() => pop(dots[i], 1.5))));
      await ride(arcs[3], 700);
      pop(dots[3], 1.5);
      await ride(arcs[4], 760);
      await ride(arcs[5], 420);
      await pop(check, 1.28);
      trail.forEach((dot, i) => dot.animate([{ fillOpacity: .2 }, { fillOpacity: 1, offset: .3 }, { fillOpacity: .2 }], { duration: 600, delay: i * 70 }));
      playing = false;
    }
    new IntersectionObserver((entries, observer) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      observer.disconnect();
      setTimeout(play, 700); // after the page has settled
    }, { threshold: .6 }).observe(svg);
    svg.addEventListener("click", play);
  })();

  /* ---------- Enlarged figures ----------
     Genie: the image is drawn in thin rows that leave the button one after another, so it pours out of the
     button and back into it. The canvas only shows the way there; at rest it is an ordinary <img>. */
  (() => {
    const box = $(".lightbox");
    if (!box?.showModal) return;
    const canvas = $(".genie", box);
    const pen = canvas.getContext("2d");
    const stage = $(".lightbox-stage", box);
    const image = $("img", stage);
    let from = null; // { figure, button }
    let busy = false;

    const visibleImage = (figure) => $$("img", figure).find((img) => img.offsetWidth);

    // A sharp copy of the part of the image the stage shows.
    function snapshot(rect, ratio) {
      const copy = make("canvas");
      copy.width = Math.round(rect.width * ratio);
      copy.height = Math.round(rect.height * ratio);
      const ink = copy.getContext("2d");
      ink.fillStyle = getComputedStyle(stage).backgroundColor;
      ink.fillRect(0, 0, copy.width, copy.height);
      ink.drawImage(image, -stage.scrollLeft * ratio, 0, image.offsetWidth * ratio, image.offsetHeight * ratio);
      ink.strokeStyle = getComputedStyle(root).getPropertyValue("--brand"); // an edge, so the funnel shows on a page of the same color
      ink.globalAlpha = .55;
      ink.lineWidth = 3 * ratio;
      ink.strokeRect(0, 0, copy.width, copy.height);
      return copy;
    }

    function pour(opening) {
      const ratio = Math.min(devicePixelRatio || 1, 2);
      const rect = stage.getBoundingClientRect();
      const neck = from.button.getBoundingClientRect();
      const neckX = neck.left + neck.width / 2;
      const neckY = clamp(neck.top + neck.height / 2, 0, innerHeight);
      const picture = snapshot(rect, ratio);
      canvas.width = innerWidth * ratio;
      canvas.height = innerHeight * ratio;
      const ROWS = Math.min(240, Math.ceil(rect.height / 2));
      const SPREAD = .9; // how far the last row trails the first
      const leadsTop = neckY > rect.top + rect.height / 2; // the edge furthest from the button leaves first
      const ease = (t) => t < .5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2;
      const DURATION = opening ? 560 : 460;

      const draw = (progress) => {
        pen.setTransform(ratio, 0, 0, ratio, 0, 0);
        pen.clearRect(0, 0, innerWidth, innerHeight);
        const edge = (v) => {
          const e = ease(clamp(progress * (1 + SPREAD) - SPREAD * (leadsTop ? v : 1 - v)));
          const width = 10 + (rect.width - 10) * e;
          const middle = neckX + (rect.left + rect.width / 2 - neckX) * e;
          return { y: neckY + (rect.top + v * rect.height - neckY) * e, left: middle - width / 2, width };
        };
        let above = edge(0);
        for (let row = 0; row < ROWS; row++) {
          const below = edge((row + 1) / ROWS);
          const height = below.y - above.y;
          if (height > 0) {
            pen.drawImage(picture, 0, row / ROWS * picture.height, picture.width, picture.height / ROWS, above.left, above.y, above.width, height + .6);
          }
          above = below;
        }
      };
      return new Promise((resolve) => {
        const start = performance.now();
        const step = (now) => {
          const t = clamp((now - start) / DURATION);
          draw(opening ? t : 1 - t);
          if (t < 1) requestAnimationFrame(step);
          else resolve();
        };
        draw(opening ? 0 : 1);
        requestAnimationFrame(step);
      }).finally(() => pen.clearRect(0, 0, innerWidth, innerHeight));
    }
    // If a browser cannot draw the image, the figure still opens and closes, only without the pour.
    async function tryPour(opening) {
      if (still()) return;
      box.classList.add("is-pouring");
      try { await pour(opening); } catch { /* no animation */ }
      if (opening) box.classList.remove("is-pouring");
    }

    async function open(figure, button) {
      const source = visibleImage(figure);
      if (busy || !source) return;
      busy = true;
      from = { figure, button };
      image.src = source.currentSrc || source.src;
      image.alt = source.alt || source.getAttribute("aria-label") || "";
      await image.decode().catch(() => {});
      // As large as fits; on phones at least 760px wide, so chart labels stay readable and the stage scrolls.
      const shape = source.naturalWidth / source.naturalHeight;
      const width = Math.max(Math.min(innerWidth - 48, (innerHeight - 140) * shape, 1500), Math.min(760, (innerHeight - 140) * shape));
      image.style.width = `${width}px`;
      image.style.height = `${width / shape}px`;
      box.showModal();
      root.style.overflow = "hidden";
      stage.scrollLeft = 0;
      figure.classList.add("is-out");
      stage.focus({ preventScroll: true });
      await tryPour(true);
      busy = false;
    }
    async function close() {
      if (busy || !box.open) return;
      busy = true;
      box.classList.add("is-closing");
      await tryPour(false);
      box.close();
    }
    // Every way out ends here, including a browser that closes the dialog by itself.
    box.addEventListener("close", () => {
      box.classList.remove("is-closing", "is-pouring");
      root.style.overflow = "";
      from.figure.classList.remove("is-out");
      if (!still()) from.button.animate([{ transform: "none" }, { transform: "scale(1.2, .85)", offset: .3 }, { transform: "scale(.95, 1.06)", offset: .6 }, { transform: "none" }], { duration: 320, easing: "ease-out" });
      from.button.focus({ preventScroll: true });
      busy = false;
    });
    box.addEventListener("cancel", (event) => { event.preventDefault(); close(); });
    box.addEventListener("click", (event) => { if (event.target === box || event.target.closest(".lightbox-close")) close(); });

    $$(".fig").forEach((figure) => {
      const button = $(".fig-zoom", figure);
      const chapter = sections.findLast(({ heading }) => heading.compareDocumentPosition(figure) & Node.DOCUMENT_POSITION_FOLLOWING);
      if (chapter) button.setAttribute("aria-label", `Enlarge figure: ${chapter.title}`);
      button.hidden = false;
      button.addEventListener("click", () => open(figure, button));
    });
  })();
})();
