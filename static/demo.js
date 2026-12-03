// The scroll demo: one Gary session that the scrollbar plays forwards and backwards.
// Every state is a pure function of scroll progress p (0..1), so scrubbing back works.
(() => {
  const sec = document.getElementById("demo");
  if (!sec) return;
  const $ = (id) => document.getElementById(id);
  const app = $("app"), fly = $("fly"), cloud = $("cloud"), quiff = $("quiff"), br = $("br"), cur = $("cur");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const span = (p, a, b) => clamp((p - a) / (b - a));
  const ease = (t) => t < .5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
  const show = (el, on) => { if (el.hidden === on) el.hidden = !on; };
  const cls = (el, c, on) => el.classList.toggle(c, !!on);
  const text = (el, s) => { if (el.textContent !== s) el.textContent = s; };
  const type = (s, t) => s.slice(0, Math.round(s.length * clamp(t)));

  const U1 = "What did we decide about the Lisbon trip?";
  const U2 = "Book the 08:41 to Sintra on Tuesday, and the 17:20 back.";
  const CH = [0, .30, .50, .66, .82]; // chapter starts

  // ---------- the memory cloud: a slowly turning bank of points
  const N = 230, pts = [];
  let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const gauss = () => { let u = 0, v = 0; while (!u) u = rnd(); while (!v) v = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
  const centers = Array.from({ length: 7 }, () => [gauss() * .45, gauss() * .3, gauss() * .45]);
  for (let i = 0; i < N; i++) { const c = centers[i % 7]; pts.push([c[0] + gauss() * .22, c[1] + gauss() * .16, c[2] + gauss() * .22, .5 + rnd() * .8]); }
  const RECALL = [3, 17, 29, 44, 58, 71, 86, 99, 113, 127, 141, 160]; // the 12 memories the turn finds
  const SAVED = N; pts.push([.15, -.05, .1, 1.2]); // the memory this session makes

  let angle = 0;
  function project(i, w, h) {
    const [x, y, z] = pts[i], s = Math.sin(angle), c = Math.cos(angle);
    const rx = x * c - z * s, rz = clamp(x * s + z * c, -1.2, 1.2), k = 2.4 / (2.4 + rz);
    return [w / 2 + rx * k * w * .4, h / 2 + y * k * h * .62, k];
  }

  // ---------- canvas sizing
  function fit(cv) {
    const r = cv.getBoundingClientRect(), d = Math.min(2, devicePixelRatio || 1);
    const W = Math.round(r.width * d), H = Math.round(r.height * d);
    if (cv.width !== W || cv.height !== H) { cv.width = W; cv.height = H; }
    return [r, d];
  }

  // ---------- state for one p
  let P = 0, lastCh = -1;
  function rel(el, box) { const r = el.getBoundingClientRect(); return [r.left - box.left + r.width / 2, r.top - box.top + r.height / 2]; }
  const curPath = [ // [p, target element id or [x%, y%], click?]
    [.38, [.72, .85]], [.415, "d-tue", 1], [.445, "t-841", 1], [.47, "t-841"],
    [.62, [.5, .9]], [.665, "b-pay"], [.69, "b-pay", 1],
  ];
  function cursorAt(p, box) {
    let a = curPath[0], b = curPath[0];
    for (let i = 0; i < curPath.length; i++) { if (curPath[i][0] <= p) { a = curPath[i]; b = curPath[i + 1] || a; } }
    const at = (k) => typeof k[1] === "string" ? rel($(k[1]), box) : [k[1][0] * box.width, 32 + k[1][1] * (box.height - 32)];
    const A = at(a), B = at(b), t = b === a ? 1 : ease(span(p, a[0], b[0]));
    return [A[0] + (B[0] - A[0]) * t, A[1] + (B[1] - A[1]) * t];
  }
  let ripAt = -1;

  function apply(p) {
    // captions
    let ch = 0; CH.forEach((s, i) => { if (p >= s) ch = i; });
    if (ch !== lastCh) {
      document.querySelectorAll("#cap article").forEach((a) => cls(a, "on", +a.dataset.ch === ch));
      document.querySelectorAll("#cap .step button").forEach((s, i) => cls(s, "on", i <= ch));
      lastCh = ch;
    }
    // turn 1: the question
    text($("ct"), p < .045 ? type(U1, span(p, .005, .04)) : p > .31 && p < .355 ? type(U2, span(p, .31, .35)) : "");
    text($("u1"), p >= .045 ? U1 : "");
    show($("g1"), p >= .05);
    const arrived = RECALL.filter((_, k) => p >= .06 + k * .0095 + .05).length;
    const rec = p < .06 ? "Looking through memory ..." : arrived < 12 ? `Recalling ... ${arrived}` : 'recalled <b>12 memories</b> · 36 ms';
    if ($("rec1t").innerHTML !== rec) $("rec1t").innerHTML = rec;
    document.querySelectorAll("#mlist li").forEach((li) => {
      const i = +li.dataset.i;
      cls(li, "on", i < 4 ? p >= .09 + i * .025 : p >= .955);
    });
    text($("snum"), String(arrived));
    show($("a1"), p >= .205);
    $("a1").querySelectorAll(".w").forEach((w, i, all) => cls(w, "on", p >= .205 + (i / all.length) * .08));
    $("a1").querySelectorAll("li").forEach((li) => cls(li, "on", li.querySelector(".w.on")));
    // turn 2: the browser
    cls(app, "browsing", p >= .37 && p < .82);
    text($("u2"), p >= .355 ? U2 : "");
    show($("r2"), p >= .365);
    cls($("r2"), "run", p < .82);
    text($("r2t"), p < .82 ? "running" : "41.8s");
    show(br, p >= .37);
    const page = p < .475 ? "pg-list" : p < .625 ? "pg-login" : p < .775 ? "pg-pay" : "pg-done";
    ["pg-list", "pg-login", "pg-pay", "pg-done"].forEach((id) => cls($(id), "on", id === page));
    text($("url"), { "pg-list": "trains.example/lisbon-sintra", "pg-login": "trains.example/sign-in", "pg-pay": "trains.example/checkout", "pg-done": "trains.example/booked" }[page]);
    cls($("d-tue"), "sel", p >= .415);
    cls($("t-841"), "sel", p >= .445);
    // the Vault
    const blind = p >= .5 && p < .62;
    cls($("blind"), "on", blind);
    text($("f-user"), type("alex@example.com", span(p, .525, .55)));
    text($("f-pass"), type("••••••••••••", span(p, .555, .58)));
    text($("f-otp"), type("482 913", span(p, .585, .6)));
    $("b-login").style.filter = p >= .605 && p < .625 ? "brightness(1.3)" : "";
    // approval
    show($("ap"), p >= .695);
    const ok = p >= .755;
    cls($("ap"), "ok", ok);
    text($("aph"), ok ? "You approved the payment" : "Gary wants to pay €4.80");
    text($("apy"), ok ? "Approved" : "Approve");
    // the answer and the save
    show($("a2"), p >= .82);
    $("a2").querySelectorAll(".w").forEach((w, i, all) => cls(w, "on", p >= .82 + (i / all.length) * .05));
    text($("stools"), p < .365 ? "0" : p < .82 ? "1" : "2");
    text($("ssaved"), p >= .955 ? "1" : "0");
    // Quiff shows what Gary is doing
    const q = p < .05 ? "idle" : p < .2 ? "memory" : p < .29 ? "writing" : p < .365 ? "idle"
      : blind ? "sleeping" : p < .695 ? "command" : p < .755 ? "waiting" : p < .82 ? "command" : p < .88 ? "writing" : p < .96 ? "memory" : "done";
    const src = `/assets/quiff/${q}.gif`;
    if (!quiff.src.endsWith(src)) quiff.src = src;
    text($("sstate"), q === "sleeping" ? "vault" : q === "waiting" ? "waiting for you" : q === "idle" || q === "done" ? "idle" : "working");
    // keep the newest line in view: the feed is bottom-anchored, so nothing else to do
  }

  // ---------- drawing (every frame while the demo is on screen)
  const cctx = cloud.getContext("2d"), fctx = fly.getContext("2d");
  function draw() {
    const [cr, cd] = fit(cloud), [fr, fd] = fit(fly), box = br.hidden ? null : br.getBoundingClientRect();
    const w = cloud.width, h = cloud.height;
    cctx.clearRect(0, 0, w, h);
    const lit = new Set(RECALL.filter((_, k) => P >= .06 + k * .0095));
    const savedOn = P >= .955;
    const order = [...pts.keys()].filter((i) => i !== SAVED || savedOn);
    for (const i of order) {
      const [x, y, k] = project(i, w, h), L = lit.has(i) && P < .36, S = i === SAVED;
      const r = Math.max(.5, (S ? 2.4 : L ? 2.3 : 1.05 * pts[i][3]) * k * 1.5 * cd);
      cctx.fillStyle = S ? "#5bd68a" : L ? "#ffd29a" : `rgba(255,${170 + pts[i][3] * 40 | 0},${90 + pts[i][3] * 60 | 0},${.35 + k * .5})`;
      cctx.beginPath(); cctx.arc(x, y, r, 0, 7); cctx.fill();
      if (L || S) { cctx.strokeStyle = S ? "rgba(91,214,138,.7)" : "rgba(255,179,92,.55)"; cctx.lineWidth = cd; cctx.beginPath(); cctx.arc(x, y, r + 3 * cd, 0, 7); cctx.stroke(); }
    }
    // flying dots: from the cloud to Quiff (recall), from Quiff to the cloud (save)
    fctx.clearRect(0, 0, fly.width, fly.height);
    const qr = quiff.getBoundingClientRect();
    const Q = [(qr.left + qr.width / 2 - fr.left) * fd, (qr.top + qr.height / 2 - fr.top) * fd];
    const fromCloud = (i) => { const [x, y] = project(i, w, h); return [(cr.left - fr.left) * fd + x / cd * fd, (cr.top - fr.top) * fd + y / cd * fd]; };
    const flight = (A, B, t, color) => {
      const C = [(A[0] + B[0]) / 2, Math.min(A[1], B[1]) - 60 * fd];
      for (let s = 0; s < 6; s++) {
        const u = clamp(t - s * .035); if (u <= 0) break;
        const x = (1 - u) ** 2 * A[0] + 2 * (1 - u) * u * C[0] + u * u * B[0];
        const y = (1 - u) ** 2 * A[1] + 2 * (1 - u) * u * C[1] + u * u * B[1];
        fctx.globalAlpha = (1 - s / 6) * (t < 1 ? 1 : 0);
        fctx.fillStyle = color; fctx.beginPath(); fctx.arc(x, y, (3 - s * .4) * fd, 0, 7); fctx.fill();
      }
      fctx.globalAlpha = 1;
    };
    if (!quiff.hidden && qr.width) {
      RECALL.forEach((i, k) => { const t = span(P, .06 + k * .0095, .11 + k * .0095); if (t > 0 && t < 1) flight(fromCloud(i), Q, ease(t), "#ffb35c"); });
      for (let k = 0; k < 4; k++) { const t = span(P, .885 + k * .012, .935 + k * .012); if (t > 0 && t < 1) flight(Q, fromCloud(SAVED), ease(t), "#5bd68a"); }
    }
    // Gary's cursor
    if (box) {
      const vis = P >= .38 && P < .7 && !(P >= .5 && P < .62);
      cur.style.opacity = vis ? 1 : 0;
      const [x, y] = cursorAt(P, box);
      cur.style.transform = `translate(${x - 2}px, ${y - 2}px)`;
      const click = curPath.find((c) => c[2] && P >= c[0] && P < c[0] + .006);
      cls(cur, "click", click);
      if (click && ripAt !== click[0]) { ripAt = click[0]; const rp = $("rip"); rp.style.left = x + "px"; rp.style.top = y + "px"; rp.classList.remove("on"); void rp.offsetWidth; rp.classList.add("on"); }
      if (!click) ripAt = -1;
    }
  }

  // Scrolling picks the chapter; the chapter then plays by itself. A little scroll starts the
  // next one. Scrolling back replays the chapter you land in.
  const END = [...CH.slice(1), 1];
  const SECS = [6.5, 5.5, 4, 3, 4];
  function chapter() {
    const r = sec.getBoundingClientRect();
    if (r.top > innerHeight * .35) return -1; // not there yet
    const prog = clamp(-r.top / (r.height - innerHeight));
    return Math.min(CH.length - 1, Math.floor(prog * CH.length * .999 + .0001));
  }
  document.querySelectorAll("#cap .step button").forEach((b, i) => b.addEventListener("click", () => {
    const top = sec.getBoundingClientRect().top + scrollY;
    scrollTo({ top: top + (i + .5) / CH.length * (sec.offsetHeight - innerHeight), behavior: "smooth" });
  }));
  let visible = false, raf = 0, last = performance.now(), t0 = last, curCh = -1;
  function frame(t) {
    const dt = Math.min(.1, (t - last) / 1000); last = t;
    if (!reduced) angle = (t - t0) / 9000;
    const k = chapter();
    if (k !== curCh) {
      if (k < 0) P = 0;
      else if (P < CH[k] || P > END[k] || k < curCh) P = CH[k];
      curCh = k;
    }
    if (k >= 0) P = reduced ? END[k] - .001 : Math.min(END[k] - .0005, P + (END[k] - CH[k]) / SECS[k] * dt);
    apply(P); draw();
    raf = visible ? requestAnimationFrame(frame) : 0;
  }
  new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible && !raf) { last = performance.now(); raf = requestAnimationFrame(frame); } }, { rootMargin: "100px" }).observe(sec);
  apply(0);
})();
