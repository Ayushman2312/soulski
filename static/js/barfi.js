/* Barfi — the SOULSKI FAQ chat widget. Renders the structured blocks returned by /api/chat/. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const chat = $("#chat"), buddy = $("#buddy");
  if (!chat || !buddy) return;
  const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const chm = $("#chm"), chq = $("#chq"), chf = $("#chf"), chi = $("#chi"), say = $("#say");
  const endpoint = chat.dataset.endpoint;
  let token = (chf.querySelector("[name=csrfmiddlewaretoken]") || {}).value || "";
  // the cookie's current token (it changes on sign-in / sign-out in another tab), else the one in the page
  const csrf = () => (window.soulskiCsrf && window.soulskiCsrf()) || token;
  const KEY = "barfi_history_v1";
  let history = [];
  try { history = JSON.parse(sessionStorage.getItem(KEY) || "[]"); } catch (e) { history = []; }
  const save = () => { try { sessionStorage.setItem(KEY, JSON.stringify(history.slice(-40))); } catch (e) {} };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const md = (s) => esc(s).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/\*(.+?)\*/g, "<i>$1</i>");
  const safeUrl = (u) => (typeof u === "string" && u.startsWith("/") && !u.startsWith("//") ? u : "#");

  const render = {
    text: (b) => `<div class="blk-text">${md(b.text)}</div>`,
    list: (b) => `<ul class="blk-list">${b.items.map((i) => `<li>${md(i)}</li>`).join("")}</ul>`,
    steps: (b) => `<ol class="blk-steps">${b.items.map((i) => {
      const wide = (i.title || "").length > 9;
      return `<li class="${wide ? "wide" : ""}"><b>${esc(i.title)}</b><span>${md(i.text)}</span></li>`;
    }).join("")}</ol>`,
    table: (b) => `<div class="blk-table" tabindex="0"><table><thead><tr>${b.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${
      b.rows.map((r) => `<tr>${r.map((c) => `<td>${md(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`,
    cards: (b) => `<div class="blk-cards">${b.items.map((c) => `<article class="bcard">${c.image ? `<div class="im"><img src="${esc(c.image)}" alt="" loading="lazy">${c.badge ? `<span class="pill">${esc(c.badge)}</span>` : ""}</div>` : ""}
      <div class="bd"><b>${esc(c.title)}</b>${c.price ? `<span class="pr">${esc(c.price)}</span>` : ""}${c.subtitle ? `<p>${md(c.subtitle)}</p>` : ""}
      ${c.meta && c.meta.length ? `<ul>${c.meta.map((m) => `<li>${md(m)}</li>`).join("")}</ul>` : ""}
      ${c.url ? `<a href="${safeUrl(c.url)}">${esc(c.cta || "Open")} →</a>` : ""}</div></article>`).join("")}</div>`,
    links: (b) => `<div class="blk-links">${b.items.map((l) => `<a href="${safeUrl(l.url)}">${esc(l.label)} →</a>`).join("")}</div>`,
  };

  const addUser = (text, store = true) => {
    const d = document.createElement("div"); d.className = "msg u"; d.textContent = text; chm.appendChild(d);
    if (store) { history.push({ u: text }); save(); }
    chm.scrollTop = chm.scrollHeight;
  };
  /* a new reply appears word by word, each word fading in out of a soft blur, like smoke clearing. Fast on purpose:
     at most 22 ms between words and the whole reply is in within about 1.1 s, however long it is. Words keep their
     place from the start (only opacity and blur change), so nothing jumps. Off with reduced motion. */
  const smoke = (root) => {
    if (RM) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) if (walker.currentNode.nodeValue.trim()) nodes.push(walker.currentNode);
    const total = nodes.reduce((n, t) => n + t.nodeValue.trim().split(/\s+/).length, 0);
    const step = Math.min(22, 1100 / Math.max(total, 1));
    let i = 0;
    nodes.forEach((t) => {
      const frag = document.createDocumentFragment();
      t.nodeValue.split(/(\s+)/).forEach((part) => {
        if (!part) return;
        if (!part.trim()) { frag.appendChild(document.createTextNode(part)); return; }
        const s = document.createElement("span"); s.className = "sw"; s.textContent = part;
        s.style.setProperty("--d", `${Math.round(i++ * step)}ms`);
        frag.appendChild(s);
      });
      t.parentNode.replaceChild(frag, t);
    });
    [...root.children, ...root.querySelectorAll("li, tr")].forEach((blk) => {  // each bubble, card, list line (with its bullet) and table row fades in as its first word starts
      const first = blk.querySelector(".sw");
      blk.style.setProperty("--d", first ? first.style.getPropertyValue("--d") : `${Math.round(i * step)}ms`);
    });
    root.classList.add("smoke");
  };

  const addBot = (data, store = true) => {
    const d = document.createElement("div"); d.className = "msg b";
    d.innerHTML = (data.blocks || []).map((b) => (render[b.type] ? render[b.type](b) : "")).join("");
    if (store) smoke(d);  // only new replies; restored history shows at once
    chm.appendChild(d);
    setChips(data.suggestions || []);
    if (store) { history.push({ b: data }); save(); }
    requestAnimationFrame(() => (chm.scrollTop = d.offsetTop - 12));
  };
  const setChips = (list) => { chq.innerHTML = list.map((s) => `<button type="button">${esc(s)}</button>`).join(""); };

  let busy = false;
  const ask = async (message, showUser = true) => {
    if (busy) return; busy = true;
    if (showUser && message) addUser(message);
    const ty = document.createElement("div"); ty.className = "typing"; ty.innerHTML = "<i></i><i></i><i></i>";
    chm.appendChild(ty); chm.scrollTop = chm.scrollHeight;
    const started = performance.now();
    try {
      const post = () => fetch(endpoint, { method: "POST", headers: { "Content-Type": "application/json", "X-CSRFToken": csrf() }, body: JSON.stringify({ message }), credentials: "same-origin" });
      let res = await post();
      if (res.status === 403) {  // out-of-date token: core/csrf.py sends a fresh one, try once more
        const j = await res.json().catch(() => ({}));
        if (j.csrf) { token = j.csrf; res = await post(); }
      }
      if (!res.ok) throw new Error(res.status);
      const data = await res.json();
      const delay = RM ? 0 : Math.max(0, 250 - (performance.now() - started));  // a short typing beat, then the reply
      setTimeout(() => { ty.remove(); addBot(data); busy = false; }, delay);
    } catch (e) {
      ty.remove(); busy = false;
      addBot({ blocks: [{ type: "text", text: "I couldn't reach the snow station just now. Please try again, or use the Contact page." }], suggestions: [] }, false);
    }
  };

  chq.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) ask(b.textContent); });
  chf.addEventListener("submit", (e) => { e.preventDefault(); const v = chi.value.trim(); if (!v) return; chi.value = ""; ask(v); });

  const open = (o) => {
    chat.classList.toggle("off", !o); buddy.setAttribute("aria-expanded", o);
    say.classList.add("off"); const p = $("#ping"); if (p) p.hidden = true;
    if (o) {
      if (!chm.children.length) {
        if (history.length) history.forEach((h) => (h.u ? addUser(h.u, false) : addBot(h.b, false)));
        else ask("", false);
      }
      setTimeout(() => chi.focus({ preventScroll: true }), 250);
    }
  };
  buddy.addEventListener("click", () => open(chat.classList.contains("off")));
  $("#chx").addEventListener("click", () => open(false));
  $("#chr").addEventListener("click", () => { history = []; save(); chm.innerHTML = ""; ask("", false); });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && !chat.classList.contains("off")) open(false); });
  say.addEventListener("click", (e) => { if (e.target.id === "sayx") { say.classList.add("off"); stop = true; return; } open(true); });

  /* the speech bubble never covers anything marked data-keep-clear, e.g. the Book Now pre-sale tag (client, 1 Dec 2026).
     The bubble keeps its place in the layout while hidden, so Barfi's box is where it would show. */
  const bot = $("#bot") || buddy.parentElement;
  const blocked = () => {
    const b = bot.getBoundingClientRect();
    return [...document.querySelectorAll("[data-keep-clear]")].some((el) => {
      const r = el.getBoundingClientRect();
      return r.width > 0 && r.right > b.left && r.left < b.right && r.bottom > b.top && r.top < b.bottom;
    });
  };
  const keepClear = () => { if (!say.classList.contains("off") && blocked()) say.classList.add("off"); };
  addEventListener("scroll", keepClear, { passive: true });
  addEventListener("resize", keepClear);

  /* the speech bubble pops up with a new line every few seconds */
  const lines = ["Hi! I'm Barfi ❄ Ask me anything.", "Never skied? Tap me, I'll explain 🎿", "What's in the Festival Pass? 📋", "Snowmobile, ATV or spa? I know the prices ✨", "What happens on day 1? Ask me!"];
  let li = 0, stop = false;
  const cycle = () => {
    if (stop || !chat.classList.contains("off")) return;
    say.classList.add("off");
    setTimeout(() => {
      if (blocked()) return;  // something that must stay visible is under Barfi right now: skip this line
      $("#sayt").textContent = lines[li++ % lines.length]; say.classList.remove("off"); setTimeout(() => say.classList.add("off"), 4200);
    }, 350);
  };
  setTimeout(cycle, 2200); setInterval(cycle, 8000);
})();
