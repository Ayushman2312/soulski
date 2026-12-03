/* Payment page (29 Nov 2026, amounts 3 Dec 2026): method tabs, deposit / full / custom amount switch, copy buttons,
   "I've paid" reveals the upload, screenshot preview with size and type checks. Works without JS too (all shown). */
(() => {
  const form = document.getElementById("payform");
  if (!form) return;
  const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const MAX_MB = 8, TYPES = ["image/jpeg", "image/png", "image/webp"];

  /* ---- tabs: UPI QR (default) | Bank transfer. UPI is switched off above the UPI limit (₹1,00,000) ---- */
  const tabs = $$('[role="tab"]', form), method = $("#pay-method");
  const upiTab = tabs.find((t) => t.dataset.method === "upi"), bankTab = tabs.find((t) => t.dataset.method === "bank");
  const off = (t) => t.getAttribute("aria-disabled") === "true";
  const show = (tab, focus) => {
    if (!tab || off(tab)) return;
    tabs.forEach((t) => {
      const on = t === tab, panel = document.getElementById(t.getAttribute("aria-controls"));
      t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1;
      panel.classList.toggle("on", on);
    });
    method.value = tab.dataset.method;
    if (focus) tab.focus();
  };
  tabs.forEach((t, i) => {
    t.addEventListener("click", () => show(t));
    t.addEventListener("keydown", (e) => {
      const k = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
      if (k) { e.preventDefault(); show(tabs[(i + k + tabs.length) % tabs.length], true); }
      if (e.key === "Home") { e.preventDefault(); show(tabs[0], true); }
      if (e.key === "End") { e.preventDefault(); show(tabs[tabs.length - 1], true); }
    });
  });
  const start = tabs.find((t) => t.dataset.method === method.value) || tabs[0];
  if (start) show(start);

  /* ---- how much: deposit (default) / full balance / emailed amount / custom. Swaps the QR, the app link and
     every amount on the page; a custom amount gets its QR from the server (same private link). ---- */
  const box = $("#pamt"), plans = $$('input[name="plan"]', form);
  const UPI_MAX = +(box ? box.dataset.upiMax : 100000), MIN = +(box ? box.dataset.min : 1), MAX = +(box ? box.dataset.max : 0);
  const customWrap = $("#pamt-custom"), customIn = $("#id_custom_amount"), customErr = $("#pamt-err");
  const upiNote = $("#pamt-upi"), qrCustom = $("#qr-custom"), qrWait = $("#qr-wait"), appCustom = $("#upi-custom");
  const inr = (n) => "₹" + Number(n).toLocaleString("en-IN");
  let autoBank = false, qrTimer = 0, qrFor = 0, qrSeq = 0;

  const customValue = () => {
    const raw = ((customIn && customIn.value) || "").trim();
    if (!raw) return { v: 0, err: "" };
    const v = Math.floor(Number(raw));
    if (!Number.isFinite(v) || v <= 0) return { v: 0, err: "Enter the amount in rupees." };
    if (v < MIN || v > MAX) return { v: 0, err: "Enter an amount between " + inr(MIN) + " and " + inr(MAX) + "." };
    return { v: v, err: "" };
  };
  const setUpi = (allowed) => {
    if (!upiTab) return;
    upiTab.setAttribute("aria-disabled", allowed ? "false" : "true");
    if (!allowed && method.value === "upi") { show(bankTab); autoBank = true; }
    else if (allowed && autoBank) { show(upiTab); autoBank = false; }
  };
  const customQrReady = (v) => qrFor === v && !!$(".qr-svg svg", qrCustom);
  const showCustomQr = (on) => {
    qrCustom.classList.toggle("on", on); appCustom.classList.toggle("on", on);
    if (on) appCustom.removeAttribute("aria-disabled"); else appCustom.setAttribute("aria-disabled", "true");
  };
  const loadQr = (v) => {
    const seq = ++qrSeq;
    clearTimeout(qrTimer);
    qrTimer = setTimeout(async () => {
      try {
        const r = await fetch(box.dataset.qrUrl + "?amount=" + v, { headers: { Accept: "application/json" }, credentials: "same-origin" });
        const d = await r.json();
        if (seq !== qrSeq) return;
        if (!d.ok || !d.upi) return;
        $(".qr-svg", qrCustom).innerHTML = d.qr;
        appCustom.href = d.uri; qrFor = v;
        setPlan();
      } catch (e) { /* the bank transfer and UPI ID still work */ }
    }, 350);
  };
  const setPlan = () => {
    const cur = plans.find((p) => p.checked);
    if (!cur) return;
    const custom = cur.value === "custom";
    if (customWrap) customWrap.toggleAttribute("data-collapsed", !custom);
    let value = +cur.dataset.value || 0, label = cur.dataset.amount;
    if (custom) {
      const c = customValue();
      value = c.v; label = c.v ? inr(c.v) : "";
      customErr.hidden = !c.err; customErr.textContent = c.err;
    } else if (customErr) customErr.hidden = true;
    $$("[data-plan]").forEach((el) => { if (el.dataset.plan !== "custom") el.classList.toggle("on", el.dataset.plan === cur.value); });
    $$("[data-amount]:not(input)").forEach((el) => { el.textContent = label || "–"; });
    $$(".paysum-due").forEach((el) => { el.hidden = !value; });
    const upiOk = !value || value <= UPI_MAX;
    if (upiNote) upiNote.hidden = upiOk;
    setUpi(upiOk);
    if (!qrCustom) return;
    if (!custom) { showCustomQr(false); qrWait.hidden = true; return; }
    if (!value) { showCustomQr(false); qrWait.textContent = "Enter your amount above to see the QR code."; qrWait.hidden = false; return; }
    if (!upiOk) { showCustomQr(false); qrWait.hidden = true; return; }
    if (customQrReady(value)) { showCustomQr(true); qrWait.hidden = true; return; }
    showCustomQr(false); qrWait.textContent = "Loading your QR code…"; qrWait.hidden = false;
    loadQr(value);
  };
  plans.forEach((p) => p.addEventListener("change", () => { setPlan(); if (p.value === "custom" && p.checked && customIn) customIn.focus(); }));
  if (customIn) customIn.addEventListener("input", setPlan);
  setPlan();

  /* ---- copy buttons ---- */
  $$("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
    const label = $("span", b), was = label.textContent;
    try { await navigator.clipboard.writeText(b.dataset.copy); label.textContent = "Copied"; }
    catch (e) { label.textContent = "Select & copy"; }
    b.classList.add("done");
    setTimeout(() => { label.textContent = was; b.classList.remove("done"); }, 1800);
  }));

  /* ---- I've paid → the upload ---- */
  const up = $("#pupload"), cta = $("#paid-cta");
  $("#ivepaid").addEventListener("click", () => {
    up.removeAttribute("data-collapsed"); cta.hidden = true;
    up.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  });
  if (!up.hasAttribute("data-collapsed")) cta.hidden = true;

  /* ---- screenshot: preview, drag and drop, checks before sending ---- */
  const input = $('input[type="file"]', form), drop = $("#drop"), err = $("#drop-err");
  const empty = $(".drop-empty", drop), full = $(".drop-full", drop), img = $("#drop-img"), name = $("#drop-name");
  let url = "";
  const problem = (f) => !f ? "Please choose your payment screenshot." : !TYPES.includes(f.type) ? "Please choose a JPG, PNG or WebP image."
    : f.size > MAX_MB * 1048576 ? `That image is over ${MAX_MB} MB. Please choose a smaller screenshot.` : "";
  const preview = () => {
    const f = input.files[0], p = f ? problem(f) : "";
    err.hidden = !p; err.textContent = p; drop.classList.toggle("invalid", !!p);
    if (url) URL.revokeObjectURL(url);
    if (!f || p) { full.hidden = true; empty.hidden = false; return; }
    url = URL.createObjectURL(f); img.src = url; name.textContent = f.name;
    full.hidden = false; empty.hidden = true;
  };
  input.addEventListener("change", preview);
  ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", (e) => {
    if (!e.dataTransfer.files.length) return;
    const dt = new DataTransfer(); dt.items.add(e.dataTransfer.files[0]); input.files = dt.files; preview();
  });

  const btn = $("#upload-btn");
  form.addEventListener("submit", (e) => {
    const cur = plans.find((x) => x.checked);
    if (cur && cur.value === "custom" && !customValue().v) {
      e.preventDefault();
      customErr.hidden = false; customErr.textContent = customValue().err || "Enter the amount you are paying.";
      customIn.focus(); return;
    }
    const p = problem(input.files[0]);
    if (p) { e.preventDefault(); err.hidden = false; err.textContent = p; drop.classList.add("invalid"); drop.focus?.(); return; }
    btn.disabled = true; btn.lastChild.textContent = " Uploading…";
  });
  /* Back after uploading brings the page back from the browser's memory: ask the server again instead. The link is
     used up by then, so the guest lands on their booking ("verifying your payment"), never on a stale "I've paid". */
  addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); else btn.disabled = false; });

  /* the link works for a few minutes: count down, then switch the page off and point to the account's Pay now */
  const timer = $("#pay-timer"), expired = $("#pay-expired");
  const ends = Date.now() + (+form.dataset.seconds || 0) * 1000;
  const tick = () => {
    const s = Math.max(0, Math.round((ends - Date.now()) / 1000));
    if (timer) timer.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    if (s > 0) return setTimeout(tick, 1000);
    form.hidden = true; expired.hidden = false;
    $$(".paysum-due").forEach((el) => { el.hidden = true; });
  };
  tick();
})();
