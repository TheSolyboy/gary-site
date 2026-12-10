// The theme gallery: cards with a live preview drawn from each theme's own values, search,
// order, and the form that adds a theme by its GitHub link.
//
// Nothing from a theme (name, author, description) ever goes into innerHTML or a style string.
// Text is set with textContent, and the only styles a theme touches are custom properties set
// with style.setProperty from values this file checks again: #rrggbb colours, numbers inside
// their ranges, fonts picked from a fixed table, choices from fixed lists, and the one address of
// the theme's own background picture (built from the listing's checked base and a listed name).
// The stylesheet of a theme is never loaded on this page: a card draws only what the JSON says.
(() => {
  const grid = document.getElementById("tm-grid");
  if (!grid) return;

  const $ = (id) => document.getElementById(id);
  const PAGE = 24;

  // ---------------------------------------------------------------- small helpers
  const h = (tag, cls, text) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  };
  const HEX = /^#[0-9a-f]{6}$/;
  const rgb = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const rgba = (c, a) => { const [r, g, b] = rgb(c); return `rgba(${r}, ${g}, ${b}, ${a})`; };
  const lum = (c) => {
    const [r, g, b] = rgb(c).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const ratio = (a, b) => { const x = lum(a), y = lum(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); };
  const number = (v, lo, hi, dflt) => (typeof v === "number" && isFinite(v) ? Math.min(hi, Math.max(lo, v)) : dflt);

  const SYSTEM = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif';
  const SYSTEM_MONO = 'ui-monospace, SFMono-Regular, Menlo, Consolas, monospace';
  const SANS = { jakarta: `"Plus Jakarta Sans", ${SYSTEM}`, system: SYSTEM, serif: 'Georgia, "Times New Roman", serif', mono: SYSTEM_MONO };
  const MONO = { geist: `"Geist Mono", ${SYSTEM_MONO}`, system: SYSTEM_MONO };
  const COLORS = ["bg", "accent", "accent2", "text", "muted", "dim", "ok", "wait", "err", "link", "panel", "glow"];
  const pick = (v, list, dflt) => (typeof v === "string" && list.includes(v) ? v : dflt);
  const FILE = /^[a-z0-9][a-z0-9._-]{0,63}$/;

  // Where a theme's background picture is: the listing's `files_url` (the repo at the commit that
  // was checked) and a name the theme lists. The browser loads it from there; this site holds no
  // theme file. Anything that does not look exactly right gives no picture.
  function pictureUrl(item, name) {
    const base = item && item.files_url, t = item && item.theme;
    if (typeof base !== "string" || typeof name !== "string" || !FILE.test(name)) return "";
    if (!t || !Array.isArray(t.assets) || !t.assets.includes(name)) return "";
    if (!/^https?:\/\/[a-z0-9.-]+(:\d+)?\/[A-Za-z0-9._\/-]*\/$/.test(base) || base.includes("..")) return "";
    const local = /^http:\/\/(127\.0\.0\.1|localhost)(:|\/)/.test(base) && /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
    return base.startsWith("https://") || local ? base + name : "";
  }

  // pictures load when their card comes near the screen: a theme may carry 2 MB of background
  const seen = "IntersectionObserver" in window ? new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      seen.unobserve(e.target);
      const url = e.target.dataset.src;
      if (!url) return;
      const im = new Image();
      im.referrerPolicy = "no-referrer";
      im.onload = () => { e.target.style.setProperty("--t-img", `url("${url}")`); e.target.classList.add("on"); };
      im.src = url;
    });
  }, { rootMargin: "300px" }) : null;

  // ---------------------------------------------------------------- the preview
  // A sliver of the Gary app: the icon rail, a glass panel with a heading, two lines of text,
  // status chips, a row of dot-chart cells and the main button.
  function preview(t, item) {
    const c = t && t.colors, f = (t && t.fonts) || {}, g = (t && t.glass) || {}, r = (t && t.radius) || {}, px = (t && t.pixels) || {};
    if (!c || COLORS.some((k) => typeof c[k] !== "string" || !HEX.test(c[k]))) return h("div", "tp tp-bad", "No preview");
    const el = h("div", "tp");
    const sans = SANS[f.sans] || SANS.jakarta;
    const set = (k, v) => el.style.setProperty(k, v);
    COLORS.forEach((k) => set("--t-" + k, c[k]));
    set("--t-glass", rgba(c.panel, number(g.opacity, 0, 1, 0.55)));
    set("--t-line", rgba(c.text, 0.14));
    ["accent", "ok", "wait", "err"].forEach((k) => set(`--t-${k}-a`, rgba(c[k], 0.18)));
    set("--t-blur", number(g.blur, 0, 40, 22) + "px");
    set("--t-rc", number(r.control, 0, 16, 10) + "px");
    set("--t-rk", number(r.card, 0, 24, 14) + "px");
    set("--t-px", String(number(px.glow, 0, 1, 1)));
    set("--t-glowc", rgba(c.glow, 0.85));
    set("--t-on", ratio(c.accent, "#0b0b0b") >= ratio(c.accent, "#ffffff") ? "#0b0b0b" : "#ffffff");
    set("--t-sans", sans);
    set("--t-mono", MONO[f.mono] || MONO.geist);
    set("--t-display", f.display === "mono" ? SYSTEM_MONO : f.display === "sans" ? sans : '"Doto", "Geist Mono", ' + SYSTEM_MONO);
    el.dataset.scheme = t.scheme === "light" ? "light" : "dark";

    // schema 2: the structured choices. A round-one theme has none of them and gets Gary's own.
    const bg = t.background || {}, lay = t.layout || {}, btn = t.buttons || {};
    const density = pick(lay.density, ["compact", "normal", "roomy"], "normal");
    el.dataset.density = density;
    el.dataset.messages = pick(lay.messages, ["plain", "bubbles"], "bubbles");
    el.dataset.btn = pick(btn.style, ["glass", "solid", "outline"], "glass");
    el.dataset.shape = pick(btn.shape, ["round", "pill", "square"], "round");
    set("--t-veil", rgba(c.bg, number(bg.dim, 0, 0.9, 0)));
    set("--t-bgblur", number(bg.blur, 0, 40, 0) * 0.4 + "px");
    const fit = pick(bg.fit, ["cover", "contain", "tile"], "cover");
    const url = bg.image ? pictureUrl(item, bg.image) : "";
    if (url) {
      const pic = h("span", "tp-bg " + fit);
      pic.dataset.src = url;
      if (seen) seen.observe(pic);
      else { pic.style.setProperty("--t-img", `url("${url}")`); pic.classList.add("on"); }
      el.append(pic, h("span", "tp-veil"));
    }

    el.append(h("span", "tp-glow"));
    const rail = h("div", "tp-rail");
    ["", "on", "", ""].forEach((on) => rail.append(h("i", "tp-ic" + (on ? " " + on : ""))));
    const panel = h("div", "tp-panel");
    const head = h("div", "tp-head");
    head.append(h("b", "", "This morning"), h("span", "tp-num", "12"));
    const chips = h("div", "tp-chips");
    chips.append(h("span", "tp-chip ok", "done"), h("span", "tp-chip wait", "queued"), h("span", "tp-chip err", "failed"));
    const dots = h("div", "tp-dots");
    [1, 2, 1, 3, 4, 2, 3, 4, 4, 3, 2, 4, 3, 5, 4, 3].forEach((n) => dots.append(h("i", "d" + n)));
    const foot = h("div", "tp-foot");
    foot.append(h("span", "tp-btn", "Approve"), h("span", "tp-btn quiet", "Later"), h("span", "tp-link", "Details"));
    panel.append(head, h("p", "tp-you", "What did you do today?"), h("p", "tp-t", "Read 12 pages, saved 3 memories."), h("p", "tp-m", "Next run 07:30, market brief"), chips, dots, foot);
    el.append(rail, panel);
    return el;
  }

  // ---------------------------------------------------------------- a card
  // The cards the demo at /demo/ can dress itself in: this site's own examples, which the demo
  // carries (its source lists the same names: src/demo/themes.ts and packages.ts in the Gary repo).
  // Keyed by the listing's id, so a stranger's theme with the same name gets no link. The demo
  // takes the name in its address: /demo/?theme=<name>. tests/test_themes.py checks this list
  // against the demo that is in static/demo/.
  const DEMO = {
    "thesolyboy/gary-site/examples/paper": "paper",
    "thesolyboy/gary-site/examples/terminal": "terminal",
    "thesolyboy/gary-site/examples/violet-hour": "violet-hour",
    "thesolyboy/gary-site/examples/folio": "folio",
    "thesolyboy/gary-site/examples/blueprint": "blueprint",
  };

  const installs = (n) => (n === 1 ? "1 install" : n > 0 ? n.toLocaleString("en") + " installs" : "No installs yet");

  function tag(text, why) {
    const el = h("span", "tm-tag", text);
    el.title = why;
    return el;
  }

  function card(t) {
    const art = h("article", "tm-card");
    const pv = preview(t.theme, t);
    pv.setAttribute("role", "img");
    pv.setAttribute("aria-label", "A preview of the theme " + t.name + ", drawn from its own colours");
    const body = h("div", "tm-body");
    const by = h("p", "tm-by");
    by.append("by ", h("b", "", t.author), h("span", "", " · v" + t.version + (t.theme && t.theme.scheme === "light" ? " · light" : " · dark")));
    const tags = h("p", "tm-tags");
    const th = t.theme || {};
    if (th.css) tags.append(tag("Restyles the layout", "Carries a stylesheet. It changes how the desktop app and the web UI are laid out. On the iPhone the colours, picture and button choices still apply."));
    if (th.background && th.background.image) tags.append(tag("Background picture", "Has its own background picture, on every Gary app."));
    const get = h("p", "tm-get");
    const how = h("code", "", "Themes > search for ");
    how.append(h("b", "nm", t.name));
    get.append("In Gary: ", how);
    const meta = h("p", "tm-meta");
    meta.append(h("span", "tm-n", installs(t.installs)));
    if (typeof t.url === "string" && t.url.startsWith("https://github.com/")) {
      const a = h("a", "tm-repo", t.repo);
      a.href = t.url;
      a.rel = "noopener noreferrer";
      a.title = "Open the repo on GitHub";
      meta.append(a);
    }
    body.append(h("h3", "tm-name", t.name), by);
    if (tags.children.length) body.append(tags);
    if (t.description) body.append(h("p", "tm-desc", t.description));
    body.append(get);
    const demo = Object.prototype.hasOwnProperty.call(DEMO, t.id) ? DEMO[t.id] : "";
    if (demo) {
      const a = h("a", "btn light sm tm-try", "Try it");
      a.href = "/demo/?theme=" + demo;
      a.target = "_blank";
      a.rel = "noopener";
      a.title = "Open the demo of Gary dressed in " + t.name + ". Nothing is installed anywhere.";
      const row = h("p", "tm-actions");
      row.append(a);
      body.append(row);
    }
    body.append(meta);
    art.append(pv, body);
    return art;
  }

  // ---------------------------------------------------------------- the gallery
  const state = { q: "", sort: "new", shown: 0, total: 0, seq: 0, busy: false };
  const countEl = $("tm-count"), emptyEl = $("tm-empty"), moreEl = $("tm-more");

  function status() {
    const q = state.q ? ` for "${state.q}"` : "";
    countEl.textContent = state.total === 1 ? `1 theme${q}` : `${state.total} themes${q}`;
    const none = state.total === 0;
    emptyEl.hidden = !none;
    countEl.hidden = none && !state.q;
    if (none) {
      $("tm-empty-h").textContent = state.q ? "Nothing matches that." : "No themes here yet.";
      $("tm-empty-p").textContent = state.q
        ? "Try another word, or add the theme you were looking for."
        : "The first one can be yours. Make a theme, put it in a public GitHub repo and paste the link below.";
    }
    moreEl.hidden = state.shown >= state.total;
  }

  async function load(reset) {
    if (reset) { state.shown = 0; state.seq++; grid.replaceChildren(); }
    const seq = state.seq;
    const qs = new URLSearchParams({ sort: state.sort, limit: PAGE, offset: state.shown });
    if (state.q) qs.set("q", state.q);
    moreEl.disabled = true;
    try {
      const r = await fetch("/api/themes?" + qs);
      if (!r.ok) throw new Error();
      const d = await r.json();
      if (seq !== state.seq) return; // a newer search is on its way
      d.themes.forEach((t) => grid.append(card(t)));
      state.shown += d.themes.length;
      state.total = d.total;
      status();
    } catch {
      if (seq !== state.seq) return;
      countEl.hidden = false;
      countEl.textContent = "Could not load the themes. Check your connection and reload.";
    } finally {
      moreEl.disabled = false;
    }
  }

  const searchForm = $("tm-search"), qEl = $("tm-q");
  let timer;
  const search = () => { state.q = qEl.value.trim(); load(true); };
  qEl.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(search, 220); });
  searchForm.addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(timer); search(); });
  document.querySelectorAll(".tm-tab").forEach((b) => b.addEventListener("click", () => {
    if (state.sort === b.dataset.sort) return;
    state.sort = b.dataset.sort;
    document.querySelectorAll(".tm-tab").forEach((x) => { const on = x === b; x.classList.toggle("on", on); x.setAttribute("aria-pressed", String(on)); });
    load(true);
  }));
  moreEl.addEventListener("click", () => load(false));

  // ---------------------------------------------------------------- add a theme
  const form = $("tm-add"), msg = $("tm-msg"), result = $("tm-result"), send = $("tm-send");

  function say(text, errors) {
    msg.replaceChildren();
    if (!text) return;
    msg.append(h("p", "tm-err", text));
    if (errors && errors.length) {
      const ul = h("ul", "tm-errs");
      errors.forEach((e) => ul.append(h("li", "", String(e))));
      msg.append(ul);
    }
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = form.url.value.trim();
    say("");
    result.hidden = true;
    if (!url) { say("Paste the link to your repo first."); form.url.focus(); return; }
    send.disabled = true; send.textContent = "Checking…";
    try {
      const r = await fetch("/api/themes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, website: form.website.value }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) { say(d.error || "Something went wrong. Try again in a minute.", d.errors); return; }
      if (!d.theme) { say("Something went wrong. Try again in a minute."); return; }
      result.replaceChildren(
        h("p", "tm-ok", r.status === 201 ? "Added. This is how it looks to everyone." : d.updated ? "Updated to the latest commit." : "Already listed, and nothing has changed since."),
        card(d.theme),
      );
      result.hidden = false;
      if (window.pixelSweep) window.pixelSweep(result, "rgba(255,179,92,.22)", 700);
      load(true);
    } catch (err) {
      say(err instanceof TypeError ? "Could not reach the server. Check your connection." : "Something went wrong. Try again in a minute.");
    } finally {
      send.disabled = false; send.textContent = "Add theme";
    }
  });

  load(true);
})();
