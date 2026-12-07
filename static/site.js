// copy buttons
document.querySelectorAll("[data-copy]").forEach((btn) => {
  btn.addEventListener("click", async () => {
    const text = document.querySelector(btn.dataset.copy).textContent.trim();
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const r = document.createRange();
      r.selectNodeContents(document.querySelector(btn.dataset.copy));
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      document.execCommand("copy");
      s.removeAllRanges();
    }
    const label = btn.querySelector("span");
    btn.classList.add("done"); label.textContent = "Copied";
    if (window.pixelSweep) window.pixelSweep(btn, "rgba(11,26,16,.3)", 480);
    setTimeout(() => { btn.classList.remove("done"); label.textContent = "Copy"; }, 1800);
  });
});

// the beta form
const form = document.getElementById("beta");
if (form) {
  const msg = document.getElementById("msg");
  const send = document.getElementById("send");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const email = form.email.value.trim();
    msg.className = "msg"; msg.textContent = "";
    if (!/^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/.test(email)) {
      msg.className = "msg err"; msg.textContent = "That doesn't look like an email address.";
      form.email.focus();
      return;
    }
    send.disabled = true; send.textContent = "Sending…";
    try {
      const r = await fetch("/api/beta", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, note: form.note.value, website: form.website.value }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(d.error || "Something went wrong. Try again in a minute.");
      document.getElementById("doneEmail").textContent = email;
      if (d.already) document.getElementById("doneText").firstChild.textContent = "You were already on the list. We'll send the invite to ";
      form.hidden = true;
      const done = document.getElementById("done");
      done.hidden = false;
      if (window.pixelSweep) window.pixelSweep(done, "rgba(255,179,92,.22)", 700);
    } catch (err) {
      msg.className = "msg err";
      msg.textContent = err instanceof TypeError ? "Couldn't reach the server. Check your connection." : err.message;
      send.disabled = false; send.textContent = "Request an invite";
    }
  });
}

// the nav gets a line under it once you've left the top
const nav = document.querySelector(".nav");
if (nav) {
  const solid = () => nav.classList.toggle("solid", scrollY > 24);
  addEventListener("scroll", solid, { passive: true });
  solid();
}

// the install block marks the visitor's own system
{
  const ua = navigator.userAgent, os = /Windows/.test(ua) ? "win" : /Mac|iPhone|iPad/.test(ua) ? "mac" : /Linux|Android|X11/.test(ua) ? "linux" : "";
  if (os) document.querySelectorAll(`.cmd [data-os="${os}"]`).forEach((s) => s.classList.add("on"));
}
