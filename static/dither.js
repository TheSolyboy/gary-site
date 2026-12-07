// The pixel layer: clean app UI on top, ordered-dither pixels underneath.
// - every .plate gets a dithered glow field behind its stage (the same warm glows, as pixels)
// - cards and panels (the apps cards, the beta form, the 404) get a quieter one behind their content
// - the footer's top edge dissolves from the page into the orange in a pixel wave
// - buttons get a dithered sweep on hover, Copy gets one on success
// - [data-hold] cards: hold to approve, with a segmented pixel bar
(() => {
  const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5].map((v) => (v + 0.5) / 16);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const th = (x, y) => BAYER[(y & 3) * 4 + (x & 3)];
  const hash = (x, y, s) => {
    let h = (x * 374761393 + y * 668265263 + s * 982451653) | 0;
    h = Math.imul(h ^ (h >>> 13), 1274126177);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967295;
  };
  const dpr = () => Math.min(devicePixelRatio || 1, 2);

  // ---------- fields: f(x, y, t) -> 0..1 over a w x h grid of cells
  // the plate glows, as soft blobs (centre x, centre y, radius x, radius y, strength), in 0..1 units
  const BLOBS = [[0.58, -0.06, 0.62, 0.52, 0.95], [0.7, 0.22, 0.4, 0.44, 0.35], [0.4, 1.04, 0.74, 0.5, 0.7], [-0.06, 0.8, 0.46, 0.5, 0.55]];
  // quieter ones for cards with text straight on them: the light stays in the corners
  const CARD = [[1.02, -0.08, 0.62, 0.5, 0.8], [-0.06, 1.08, 0.5, 0.42, 0.5]];
  const PANEL = [[1.06, -0.16, 0.62, 0.44, 0.9], [-0.08, 1.16, 0.5, 0.34, 0.5]];
  const LOST = [[0.14, 0.34, 0.34, 0.62, 0.85], [0.9, 1.05, 0.5, 0.5, 0.4]];
  const plateField = (seed, gain = 1, blobs = BLOBS) => (x, y, w, h, t) => {
    const u = x / w, v = y / h;
    let d = 0;
    for (const [cx, cy, rx, ry, a] of blobs) {
      const q = ((u - cx) / rx) ** 2 + ((v - cy) / ry) ** 2;
      if (q < 1) d += a * (1 - q) * (1 - q);
    }
    // a slow wave travelling through the glow
    return gain * d * (0.7 + 0.3 * Math.sin(t * 0.9 + seed + u * 9 - v * 5));
  };
  // the footer edge: the page's dark eats into the orange from above, the boundary rolling like a wave
  const edgeField = (x, y, w, h, t) => {
    const u = x / w;
    const line = 0.5 + 0.2 * Math.sin(u * 6.5 + t * 0.7) + 0.1 * Math.sin(u * 15 - t * 1.1);
    return Math.max(0, Math.min(1.2, (line - y / h) * 2.6 + 0.5));
  };

  class Layer {
    constructor(cv, field, opt) {
      Object.assign(this, { cv, field, cell: 4, colors: null, flicker: 0.16, gap: 0.8 }, opt);
      this.ctx = cv.getContext("2d");
      this.t = Math.random() * 20;
      this.size();
    }
    size() {
      const r = this.cv.getBoundingClientRect(), d = dpr();
      this.cv.width = Math.round(r.width * d);
      this.cv.height = Math.round(r.height * d);
      this.w = Math.max(1, Math.ceil(r.width / this.cell));
      this.h = Math.max(1, Math.ceil(r.height / this.cell));
      this.s = this.cell * d;
      this.draw(0);
    }
    draw(dt) {
      this.t += dt;
      const { w, h, t, ctx, s, field, colors } = this, f = Math.floor(t * 7), sz = Math.max(1, s * this.gap);
      ctx.clearRect(0, 0, this.cv.width, this.cv.height);
      const n = colors.length, runs = this.runs || (this.runs = colors.map(() => []));
      for (const r of runs) r.length = 0;
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
        let v = field(x, y, w, h, t);
        if (v <= 0.01) continue;
        v += (hash(x, y, f) - 0.5) * this.flicker;
        if (v <= th(x, y)) continue;
        runs[Math.min(n - 1, (v * n * 0.9) | 0)].push(x * s, y * s);
      }
      // one fill per colour
      for (let c = 0; c < n; c++) {
        const r = runs[c];
        if (!r.length) continue;
        ctx.fillStyle = colors[c];
        ctx.beginPath();
        for (let i = 0; i < r.length; i += 2) ctx.rect(r[i], r[i + 1], sz, sz);
        ctx.fill();
      }
    }
  }

  const layers = [];
  document.querySelectorAll(".plate").forEach((pl, i) => {
    const cv = document.createElement("canvas");
    cv.className = "dith";
    cv.setAttribute("aria-hidden", "true");
    pl.prepend(cv);
    pl.classList.add("px");
    layers.push(new Layer(cv, plateField(i * 1.7, pl.classList.contains("hero-plate") ? 0.62 : 1), { cell: 4, colors: ["rgba(120,52,14,.55)", "rgba(194,98,28,.7)", "#e2801f", "#ffb35c"] }));
  });
  // cards and panels: the same field, lower, behind the content (the host is its own stacking context)
  const DIM = ["rgba(120,52,14,.4)", "rgba(160,76,20,.5)", "rgba(194,98,28,.6)", "#c9701f"];
  [[".cards article, .wide", CARD, 0.6], [".panel", PANEL, 0.5], [".lost", LOST, 0.8]].forEach(([sel, blobs, gain]) => {
    document.querySelectorAll(sel).forEach((el, i) => {
      const cv = document.createElement("canvas");
      cv.className = "dith";
      cv.setAttribute("aria-hidden", "true");
      el.prepend(cv);
      el.classList.add("glow");
      layers.push(new Layer(cv, plateField(3 + i * 2.3, gain, blobs), { cell: 4, colors: DIM, flicker: 0.12 }));
    });
  });
  const foot = document.querySelector("footer");
  if (foot) {
    const cv = document.createElement("canvas");
    cv.className = "edge";
    cv.setAttribute("aria-hidden", "true");
    foot.prepend(cv);
    layers.push(new Layer(cv, edgeField, { cell: 6, colors: ["#0d0a08"], flicker: 0.1, gap: 1 }));
  }

  const live = new Set();
  const io = new IntersectionObserver((es) => es.forEach((e) => {
    const l = layers.find((x) => x.cv === e.target);
    e.isIntersecting ? live.add(l) : live.delete(l);
    wake();
  }), { rootMargin: "60px" });
  // the loop sleeps when nothing is on screen or the tab is hidden
  let last = 0, acc = 0, raf = 0;
  const tick = (now) => {
    acc += Math.min(0.1, (now - last) / 1000 || 0);
    last = now;
    if (acc > 1 / 20) { live.forEach((l) => l.draw(acc)); acc = 0; }
    raf = live.size && !document.hidden ? requestAnimationFrame(tick) : 0;
  };
  const wake = () => { if (!still && !raf && live.size && !document.hidden) { last = performance.now(); raf = requestAnimationFrame(tick); } };
  document.addEventListener("visibilitychange", wake);
  // the blinking square by a label rests off screen too
  const blips = new IntersectionObserver((es) => es.forEach((e) => e.target.classList.toggle("off", !e.isIntersecting)));
  document.querySelectorAll(".blip").forEach((b) => blips.observe(b));
  layers.forEach((l) => io.observe(l.cv));
  const ro = new ResizeObserver((es) => es.forEach((e) => layers.find((l) => l.cv === e.target)?.size()));
  layers.forEach((l) => ro.observe(l.cv));

  // ---------- pixel sweep across a button
  const sweep = (el, color, ms = 620) => {
    if (still) return;
    let cv = el.querySelector(":scope > canvas.sweep");
    if (!cv) { cv = document.createElement("canvas"); cv.className = "sweep"; cv.setAttribute("aria-hidden", "true"); el.prepend(cv); }
    if (cv._run) return;
    const r = el.getBoundingClientRect(), d = dpr();
    cv.width = r.width * d; cv.height = r.height * d;
    const c = cv.getContext("2d"), s = 3 * d, W = Math.ceil(cv.width / s), H = Math.ceil(cv.height / s), band = Math.max(12, W * 0.4);
    const t0 = performance.now();
    cv._run = true;
    const step = (now) => {
      const p = Math.min(1, (now - t0) / ms), head = -band + p * (W + band * 2);
      c.clearRect(0, 0, cv.width, cv.height);
      c.fillStyle = color;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
        const k = 1 - Math.abs(x - head) / band;
        if (k > th(x, y) + 0.05) c.fillRect(x * s, y * s, s - d, s - d);
      }
      if (p < 1) requestAnimationFrame(step); else { c.clearRect(0, 0, cv.width, cv.height); cv._run = false; }
    };
    requestAnimationFrame(step);
  };
  window.pixelSweep = sweep;
  document.querySelectorAll(".btn").forEach((b) => b.addEventListener("pointerenter", (e) => {
    if (e.pointerType === "mouse") sweep(b, b.classList.contains("light") ? "rgba(232,116,59,.28)" : "rgba(255,179,92,.3)");
  }));

  // ---------- hold to approve
  document.querySelectorAll("[data-hold]").forEach((card) => {
    const btn = card.querySelector(".hold"), segs = btn.querySelector(".segs"), label = btn.querySelector(".lbl");
    const N = 28, HOLD = 1600, idle = label.textContent;
    segs.innerHTML = "<i></i>".repeat(N);
    const cells = [...segs.children];
    let p = 0, dir = 0, raf = 0, prev = 0, done = false;
    const paint = () => {
      const f = p * N;
      cells.forEach((c, i) => { c.dataset.l = f >= i + 1 ? 3 : f > i + 0.66 ? 2 : f > i + 0.33 ? 1 : 0; });
      if (!done) label.textContent = p > 0 && dir > 0 ? `Approving in ${((1 - p) * HOLD / 1000).toFixed(1)} s` : idle;
    };
    const loop = (now) => {
      const dt = now - prev; prev = now;
      p = Math.max(0, Math.min(1, p + (dir > 0 ? dt / HOLD : -dt / 380)));
      paint();
      if (p >= 1 && dir > 0) { raf = 0; return finish(); }
      raf = p > 0 || dir > 0 ? requestAnimationFrame(loop) : 0;
    };
    const run = () => { if (!raf) { prev = performance.now(); raf = requestAnimationFrame(loop); } };
    const start = () => { if (done) return; dir = 1; run(); };
    const stop = () => { if (done) return; dir = -1; if (p > 0) run(); };
    const finish = () => {
      done = true;
      card.classList.add("approved");
      label.textContent = "Approved";
      sweep(btn, "rgba(255,224,166,.6)", 520);
      setTimeout(() => { done = false; p = 0; dir = 0; card.classList.remove("approved"); paint(); }, 3400);
    };
    btn.addEventListener("pointerdown", (e) => { btn.setPointerCapture(e.pointerId); start(); });
    ["pointerup", "pointercancel", "lostpointercapture"].forEach((ev) => btn.addEventListener(ev, stop));
    btn.addEventListener("keydown", (e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); start(); } });
    btn.addEventListener("keyup", (e) => { if (e.key === " " || e.key === "Enter") stop(); });
    btn.addEventListener("contextmenu", (e) => e.preventDefault());
    paint();
  });
})();
