// The pictures on the front page: small pieces of the app, built from the app's own styles and
// played on a loop. Each .plate[data-scene] holds a 380px (or data-size) stage that is scaled to
// fit; a scene is a function of time, so it can be drawn at any moment.
(() => {
  const els = [...document.querySelectorAll(".plate[data-scene]")];
  if (!els.length) return;
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const span = (u, a, b) => clamp((u - a) / (b - a));
  const ease = (t) => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  const mix = (a, b, t) => a + (b - a) * t;
  const cls = (el, c, on) => el.classList.toggle(c, !!on);
  const text = (el, s) => { if (el.textContent !== s) el.textContent = s; };
  const html = (el, s) => { if (el.innerHTML !== s) el.innerHTML = s; };
  const gif = (img, name) => { const src = `/assets/quiff/${name}.gif`; if (!img.src.endsWith(src)) img.src = src; };
  const rng = (seed) => () => (seed = (seed * 16807) % 2147483647) / 2147483647;

  // ---------- a memory, drawn the way the app's Memory screen draws it: round dots, soft glows, faint links
  const WHITE = [255, 232, 200], ORANGE = [255, 168, 88], ORANGE2 = [255, 179, 92], GREEN = [91, 214, 138];
  const rgba = (c, a) => `rgba(${c[0]},${c[1]},${c[2]},${a})`;
  const sprite = (c) => { const cv = document.createElement("canvas"); cv.width = cv.height = 64; const g = cv.getContext("2d"), gr = g.createRadialGradient(32, 32, 0, 32, 32, 32); gr.addColorStop(0, rgba(c, .55)); gr.addColorStop(.35, rgba(c, .22)); gr.addColorStop(1, rgba(c, 0)); g.fillStyle = gr; g.fillRect(0, 0, 64, 64); return cv; };
  const GLOW = [sprite(WHITE), sprite(ORANGE)], GLOW_LIT = sprite(ORANGE2), GLOW_OK = sprite(GREEN);
  function memory(n, seed, clusters, extra) {
    const r = rng(seed), gs = () => { let u = 0, v = 0; while (!u) u = r(); while (!v) v = r(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(6.2832 * v); };
    const cs = Array.from({ length: clusters }, () => [gs() * .5, gs() * .46, gs() * .5, .08 + r() * .15]);
    const pts = Array.from({ length: n }, (_, i) => { const c = cs[i % clusters], w = r() < .72 ? 1 : 2.5; return [c[0] + gs() * c[3] * w, c[1] + gs() * c[3] * w, c[2] + gs() * c[3] * w, .45 + r() * r() * 1.6, r() < .32 ? 1 : 0]; });
    const edges = []; for (let i = 0; i < n; i++) if (r() < .55) edges.push([i, (i + clusters * (1 + Math.floor(r() * 6))) % n]);
    return { pts: pts.concat(extra.map((p) => [...p, 1.5, 1])), edges, n };
  }
  function fit(cv) { const d = Math.min(2, devicePixelRatio || 1), w = cv.offsetWidth, h = cv.offsetHeight; if (cv.width !== Math.round(w * d)) { cv.width = Math.round(w * d); cv.height = Math.round(h * d); } const x = cv.getContext("2d"); x.setTransform(d, 0, 0, d, 0, 0); x.clearRect(0, 0, w, h); return [x, w, h]; }
  function drawMemory(x, m, angle, cx, cy, R, lit, saved, size) {
    const s = Math.sin(angle), c = Math.cos(angle);
    const pos = m.pts.map((p) => { const rx = p[0] * c - p[2] * s, rz = p[0] * s + p[2] * c, k = 3.4 / (3.4 + rz); return [cx + rx * k * R, cy + p[1] * k * R * .8, k]; });
    const stamp = (sp, px, py, r) => x.drawImage(sp, px - r, py - r, r * 2, r * 2);
    x.globalCompositeOperation = "lighter"; x.globalAlpha = 1; x.lineWidth = 1; x.strokeStyle = rgba([242, 160, 90], .09);
    x.beginPath(); for (const [a, b] of m.edges) { x.moveTo(pos[a][0], pos[a][1]); x.lineTo(pos[b][0], pos[b][1]); } x.stroke();
    for (let i = 0; i < m.n; i++) { const sz = m.pts[i][3]; if (sz < .95) continue; x.globalAlpha = clamp(.5 * (pos[i][2] - .45)); stamp(GLOW[m.pts[i][4]], pos[i][0], pos[i][1], sz * pos[i][2] * 7 * size); }
    x.globalAlpha = 1; x.globalCompositeOperation = "source-over";
    for (let i = 0; i < m.n; i++) { const [px, py, k] = pos[i], sz = m.pts[i][3]; x.fillStyle = rgba(m.pts[i][4] ? ORANGE : WHITE, clamp((.34 + (k - .75) * 1.1) * (.5 + sz * .5))); x.beginPath(); x.arc(px, py, Math.max(.6, sz * k * 1.15 * size), 0, 7); x.fill(); }
    const mark = (i, col, sp) => { const [px, py, k] = pos[i], r = 3.2 * k * size; x.globalCompositeOperation = "lighter"; stamp(sp, px, py, r * 7); x.globalCompositeOperation = "source-over"; x.fillStyle = rgba(col, 1); x.beginPath(); x.arc(px, py, r, 0, 7); x.fill(); x.strokeStyle = rgba(col, .9); x.lineWidth = 1.5; x.beginPath(); x.arc(px, py, r + 5, 0, 7); x.stroke(); };
    lit.forEach((i) => mark(i, ORANGE2, GLOW_LIT));
    if (saved >= 0) mark(saved, GREEN, GLOW_OK);
    return pos;
  }
  const flight = (x, A, B, t, col, sp) => {
    const mx = (A[0] + B[0]) / 2, my = Math.min(A[1], B[1]) - 60;
    for (let s = 0; s < 7; s++) { const u = clamp(t - s * .03); if (u <= 0) break; const px = (1 - u) ** 2 * A[0] + 2 * (1 - u) * u * mx + u * u * B[0], py = (1 - u) ** 2 * A[1] + 2 * (1 - u) * u * my + u * u * B[1]; x.globalAlpha = 1 - s / 7; if (!s) { x.globalCompositeOperation = "lighter"; x.drawImage(sp, px - 18, py - 18, 36, 36); x.globalCompositeOperation = "source-over"; } x.fillStyle = rgba(col, 1); x.beginPath(); x.arc(px, py, 3.4 - s * .4, 0, 7); x.fill(); }
    x.globalAlpha = 1;
  };
  const NAMED = [[-.34, -.5, .12], [.22, -.28, -.2], [-.14, -.04, .28]];
  const BIG = memory(460, 11, 13, NAMED), SMALL = memory(170, 5, 7, [[-.5, -.2, .1], [.1, .3, -.1], [.52, -.25, .2], [0, -.05, 0]]);

  // ---------- the scenes
  const scenes = {
    hero(p, t) {
      const u = (t % 11) / 11, [x, w, h] = fit(p.q(".stage canvas")), cx = w / 2, cy = h * .33, R = h * .37;
      const order = [460, 9, 31, 461, 58, 87, 462, 113], at = (n) => .06 + n * .035, go = (n) => .4 + n * .03;
      const lit = order.filter((_, n) => u >= at(n) && u < go(n));
      const pos = drawMemory(x, BIG, t / 24 + .6, cx, cy, R, lit, -1, 1);
      const Q = [cx - 12, h - 150];
      let arrived = 0;
      order.forEach((i, n) => { const f = span(u, go(n), go(n) + .13); if (f >= 1 && u < .93) arrived++; else if (f > 0 && f < 1) flight(x, pos[i], Q, ease(f), ORANGE2, GLOW_LIT); });
      p.all(".mname").forEach((el, n) => {
        const i = 460 + n, on = lit.includes(i); cls(el, "on", on); if (!on) return;
        const flip = pos[i][0] + el.offsetWidth + 20 > w; cls(el, "flip", flip);
        el.style.transform = `translate(${Math.round(pos[i][0] - (flip ? el.offsetWidth : 0))}px, ${Math.round(pos[i][1] - 9)}px)`;
      });
      const busy = u >= .06 && arrived < order.length && u < .93;
      gif(p.q(".me img"), busy ? "memory" : "idle");
      html(p.q(".say"), u < .06 || u >= .93 ? "idle" : u < go(0) ? "looking through memory" : arrived < order.length ? `recalling, ${Math.round(arrived * 1.5)} of 12` : "recalled <b>12 memories</b> · 36 ms");
    },
    memory(p, t) {
      const u = (t % 11) / 11, [x, w, h] = fit(p.q(".stage canvas")), live = u < .95, saved = live && u >= .7;
      const lit = [170, 171, 172].filter((_, n) => live && u >= .08 + n * .13);
      const pos = drawMemory(x, SMALL, t / 20, w / 2, h / 2, h * .62, lit, saved ? 173 : -1, .8);
      const f = span(u, .58, .7); if (live && f > 0 && f < 1) flight(x, [20, h + 10], pos[173], ease(f), GREEN, GLOW_OK);
      p.all(".mflow li").forEach((li, n) => cls(li, "on", live && u >= (n < 3 ? .1 + n * .13 : .54)));
    },
    browse(p, t) {
      const u = (t % 8) / 8, rows = p.all(".train"), cur = p.q(".gcur"), row = rows[1], em = row.querySelector("em");
      const A = [250, 196], B = [row.offsetLeft + em.offsetLeft + 20, row.offsetTop + 14];
      const f = ease(span(u, .12, .42)), b = ease(span(u, .56, .74)), picked = u >= .46 && u < .96, done = u >= .74 && u < .96;
      cur.style.transform = `translate(${mix(mix(A[0], B[0], f), A[0] - 30, b)}px, ${mix(mix(A[1], B[1], f), A[1], b)}px)`;
      cur.style.opacity = u < .9 ? 1 : 0;
      cls(row, "sel", picked);
      const tl = p.q(".tl"); cls(tl, "now", !done); text(tl.querySelector("em"), done ? "12.4 s" : "running");
    },
    vault(p, t) {
      const u = (t % 10) / 10, f = p.all(".f"), away = u >= .12 && u < .78;
      cls(p.q(".blind"), "on", away);
      text(f[0], "●".repeat(Math.floor(span(u, .25, .42) * 14)));
      text(f[1], "●".repeat(Math.floor(span(u, .45, .6) * 11)));
      cls(p.q(".go"), "hit", u >= .64 && u < .8);
      gif(p.q(".tq img"), away ? "sleeping" : "command");
      text(p.q(".say"), u < .12 ? "a login comes up" : away ? "looking away" : "signed in, back to work");
    },
    approve(p, t) {
      const u = (t % 9) / 9, ok = u >= .56 && u < .96, cur = p.q(".gcur"), btn = p.q(".gen"), pay = p.q(".tl.pay");
      const br = btn.getBoundingClientRect(), sr = p.stage.getBoundingClientRect();
      if (br.width) p.B = [(br.left - sr.left) / p.k + 44, (br.top - sr.top) / p.k + 16];
      const A = [320, 352], B = p.B || A, f = ease(span(u, .18, .42)), b = ease(span(u, .58, .74));
      cur.style.transform = `translate(${mix(mix(A[0], B[0], f), A[0], b)}px, ${mix(mix(A[1], B[1], f), A[1], b)}px)`;
      cur.style.opacity = u < .7 ? 1 : 0;
      cls(btn, "hit", u >= .44 && u < .56); btn.style.setProperty("--h", span(u, .44, .555).toFixed(3));
      cls(pay, "now", !ok); text(pay.querySelector("em"), ok ? "1.9 s" : "waiting"); text(pay.querySelector(".ta"), ok ? "paid €4.80" : "pay €4.80");
      cls(p.q(".approval"), "ok", ok);
      text(p.q(".approval b span"), ok ? "Approved" : "Approve this action?");
      text(p.q(".approval .why > span"), ok ? "You approved €4.80 at trains.example." : "Pay €4.80 at trains.example with the card ending 4242.");
      gif(p.q(".tq img"), ok ? "done" : "waiting"); text(p.q(".say"), ok ? "done" : "waiting for you");
    },
    jobs(p, t) {
      const u = (t % 11) / 11, min = Math.floor(398 + span(u, 0, .86) * 150), due = [420, 450, 540], names = ["Morning briefing", "Backup check", "Sintra train prices"];
      text(p.q(".clock"), String(min / 60 | 0).padStart(2, "0") + ":" + String(min % 60).padStart(2, "0"));
      let running = -1, ran = 0;
      p.all(".jrow .chip").forEach((c, i) => {
        const st = min < due[i] ? "wait" : min < due[i] + 9 ? "run" : "ok";
        if (st === "run") running = i; if (st === "ok") ran++;
        c.className = "chip " + st; text(c, st === "wait" ? "scheduled" : st === "run" ? "running" : "delivered");
      });
      gif(p.q(".tq img"), running >= 0 ? "working" : ran === 3 ? "done" : "idle");
      text(p.q(".say"), running >= 0 ? "running " + names[running] : ran === 3 ? "3 jobs delivered" : ran ? "waiting for the next one" : "you're asleep");
    },
    make(p, t) {
      const ver = (t / 5 | 0) % 3, u = (t % 5) / 5, bars = p.q(".bars");
      if (!bars.children.length) bars.innerHTML = "<i></i>".repeat(18);
      const r = rng(31 + ver * 9); let total = 0;
      [...bars.children].forEach((b, i) => { const full = .16 + r() * .84, g = ease(span(u, .04 + i * .03, .2 + i * .03)) * (1 - ease(span(u, .93, 1))); total += full * g; b.style.height = (full * g * 100).toFixed(1) + "%"; });
      text(p.q(".km"), Math.round(total * 14.6) + " km"); text(p.q(".ver"), `v${ver + 1} of 3`);
    },
  };
  const STILL = { hero: 3.4, memory: 8.2, browse: 4.4, vault: 3, approve: 3, jobs: 6.2, make: 3.2 };

  // ---------- run only what is on screen
  const plates = els.map((el) => {
    const stage = el.querySelector(".stage"), size = +el.dataset.size || 380;
    const p = { el, stage, size, k: 1, on: false, name: el.dataset.scene, q: (s) => el.querySelector(s), all: (s) => [...el.querySelectorAll(s)] };
    p.fit = () => { p.k = el.clientWidth / size; stage.style.setProperty("--k", p.k.toFixed(4)); };
    return p;
  });
  const paint = (now) => plates.forEach((p) => { if (p.on && scenes[p.name]) scenes[p.name](p, reduced ? STILL[p.name] : now / 1000); });
  let raf = 0, last = 0;
  function frame(now) {
    if (now - last > 30) { last = now; paint(now); }
    raf = plates.some((p) => p.on) && !reduced && !document.hidden ? requestAnimationFrame(frame) : 0;
  }
  const wake = () => { if (!raf) raf = requestAnimationFrame(frame); };
  const io = new IntersectionObserver((es) => { es.forEach((e) => { plates.find((p) => p.el === e.target).on = e.isIntersecting; }); wake(); }, { rootMargin: "80px" });
  const ro = new ResizeObserver(() => { plates.forEach((p) => p.fit()); wake(); });
  plates.forEach((p) => { p.fit(); io.observe(p.el); ro.observe(p.el); });
  document.addEventListener("visibilitychange", wake);
})();
