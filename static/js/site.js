/* SOULSKI site behaviour: nav, reveals, counters, countdown, hero entrance (01),
   roadmap timeline, 3D snowflake, activity filters, FAQ search, OTP inputs, booking builder. */
(() => {
  const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const inr = (n) => {
    const s = String(Math.round(n));
    if (s.length <= 3) return "₹" + s;
    return "₹" + s.slice(0, -3).replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + s.slice(-3);
  };
  window.inr = inr;

  /* ---------- forms: always send the current security token ----------
     Signing in or out in another tab, or a second tap after the first one already signed the guest in, gives the
     browser a new CSRF cookie, and a page opened before that still holds the old token, which Django refuses (that's
     the "CSRF verification failed" page). Copy the cookie's current value into the form just before it goes: Django
     accepts it as the token. core/csrf.py catches anything that still gets through. */
  const csrfCookie = () => decodeURIComponent((document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/) || [])[1] || "");
  const freshToken = (f) => { const c = csrfCookie(); if (c && f && f.querySelectorAll) $$("input[name=csrfmiddlewaretoken]", f).forEach((i) => (i.value = c)); };
  window.soulskiCsrf = csrfCookie;
  document.addEventListener("submit", (e) => freshToken(e.target), true);
  const send = (f) => (f.requestSubmit ? f.requestSubmit() : (freshToken(f), f.submit()));

  /* ---------- sign-in forms: send once ----------
     On a slow phone a second tap (or the code autofill firing again) used to post the code page twice; the second post
     carried a token the first had just replaced. One send per page; unlocked again on Back or after a few seconds. */
  $$(".auth form.form").forEach((form) => {
    const lock = (on) => { form.dataset.sent = on ? "1" : ""; $$("button[type=submit]", form).forEach((b) => (b.disabled = on)); };
    form.addEventListener("submit", (e) => {
      if (form.dataset.sent) { e.preventDefault(); return; }
      lock(true); setTimeout(() => lock(false), 8000);
    });
    addEventListener("pageshow", () => lock(false));
  });

  /* ---------- nav: phone + tablet full-screen menu ---------- */
  const nav = $("#nav"), burger = $(".burger", nav || document), mnav = $("#mnav"), root = document.documentElement;
  if (burger && mnav) {
    const set = (open) => {
      if (open) {   // the menu grows out of the burger button
        const r = burger.getBoundingClientRect();
        mnav.style.setProperty("--ox", r.left + r.width / 2 + "px");
        mnav.style.setProperty("--oy", r.top + r.height / 2 + "px");
      }
      nav.classList.toggle("open", open); mnav.classList.toggle("on", open);
      mnav.setAttribute("aria-hidden", String(!open)); mnav.inert = !open;
      root.classList.toggle("menu-open", open);
      burger.setAttribute("aria-expanded", String(open));
      burger.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    };
    burger.addEventListener("click", () => set(!mnav.classList.contains("on")));
    $$("a", mnav).forEach((a) => a.addEventListener("click", () => set(false)));
    addEventListener("keydown", (e) => { if (e.key === "Escape" && mnav.classList.contains("on")) { set(false); burger.focus(); } });
    matchMedia("(min-width: 1081px)").addEventListener("change", (e) => { if (e.matches) set(false); });
  }

  /* ---------- nav: desktop highlight that glides to the hovered link ---------- */
  const navlist = $("#navlist");
  if (navlist) {
    const ind = document.createElement("li");
    ind.className = "nav-ind"; ind.setAttribute("aria-hidden", "true"); navlist.prepend(ind);
    // the highlighted Book Now button has its own look, so the gliding highlight skips it
    const links = $$("a:not(.btn)", navlist), cur = $("a[aria-current]:not(.btn)", navlist);
    const to = (a) => {
      if (!a || !a.offsetWidth) { ind.style.opacity = 0; return; }
      ind.style.width = a.offsetWidth + "px";
      ind.style.transform = `translateX(${a.offsetLeft}px)`;
      ind.style.opacity = 1;
    };
    links.forEach((a) => { a.addEventListener("mouseenter", () => to(a)); a.addEventListener("focus", () => to(a)); });
    $$("a.btn", navlist).forEach((b) => b.addEventListener("mouseenter", () => to(cur)));
    navlist.addEventListener("mouseleave", () => to(cur));
    navlist.addEventListener("focusout", (e) => { if (!navlist.contains(e.relatedTarget)) to(cur); });
    const place = () => { ind.style.transition = "none"; to(cur); void ind.offsetWidth; ind.style.transition = ""; };
    place(); addEventListener("resize", place);
    if (document.fonts) document.fonts.ready.then(place);
  }

  /* ---------- nav: floating pill at the top, full-width bar once scrolling starts ---------- */
  if (nav) {
    let stuck = null, tick = false;
    /* Sticky tab bars ([data-dock]) float under the nav, then dock to it once they reach their sticking point.
       A zero-height marker before each bar keeps its natural position, which sticking never moves. */
    const root = document.documentElement;
    const docks = $$("[data-dock]").map((el) => {
      const mark = document.createElement("i");
      mark.className = "dock-mark"; mark.setAttribute("aria-hidden", "true");
      el.before(mark);
      return { el, mark, on: false, float: 0 };
    });
    let dockTop = -1;
    const dock = () => {
      if (!docks.length) return;
      const nb = nav.offsetTop + nav.offsetHeight;   // layout box: ignores the entrance slide-in
      if (nb !== dockTop) { dockTop = nb; root.style.setProperty("--dock-top", nb + "px"); }
      let any = false;
      docks.forEach((d) => {
        if (!d.on) d.float = parseFloat(getComputedStyle(d.el).top) || 0;   // where it sticks while floating
        const on = !!stuck && !nav.classList.contains("open") && d.mark.getBoundingClientRect().top <= d.float;
        if (on !== d.on) { d.on = on; d.el.classList.toggle("docked", on); }
        any = any || on;
      });
      nav.classList.toggle("docking", any);
    };
    const update = () => {
      tick = false;
      // a little hysteresis so the bar doesn't flicker around the threshold
      const y = window.scrollY, next = stuck ? y > 8 : y > 24;
      if (next !== stuck) { stuck = next; nav.classList.toggle("stuck", stuck); }
      const max = document.documentElement.scrollHeight - innerHeight;
      nav.style.setProperty("--p", max > 0 ? Math.min(1, y / max).toFixed(4) : 0);   // reading progress line
      dock();
    };
    addEventListener("scroll", () => { if (!tick) { tick = true; requestAnimationFrame(update); } }, { passive: true });
    addEventListener("pageshow", update);
    addEventListener("resize", update);
    if (docks.length) ["transitionend", "animationend"].forEach((e) => nav.addEventListener(e, dock));   // the nav changes height as it settles
    update();
  }

  /* ---------- toasts ---------- */
  $$(".toast").forEach((t, i) => {
    const close = () => { t.style.opacity = 0; setTimeout(() => t.remove(), 300); };
    $("button", t).addEventListener("click", close);
    setTimeout(close, 7000 + i * 600);
  });

  /* ---------- reveal on scroll ---------- */
  const rv = $$("[data-reveal]");
  if ("IntersectionObserver" in window && !RM) {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      const el = e.target, sibs = [...el.parentElement.children].filter((c) => c.hasAttribute("data-reveal"));
      el.style.transitionDelay = Math.min(sibs.indexOf(el), 6) * 80 + "ms";
      el.classList.add("in"); io.unobserve(el);
    }), { rootMargin: "0px 0px -8% 0px" });
    rv.forEach((el) => io.observe(el));
  } else rv.forEach((el) => el.classList.add("in"));

  /* ---------- counters ---------- */
  const fmt = (v) => Math.round(v).toLocaleString("en-IN");
  $$("[data-count]").forEach((el) => {
    const end = +el.dataset.count, from = +(el.dataset.from || 0);
    if (RM || !("IntersectionObserver" in window)) { el.textContent = fmt(end); return; }
    el.textContent = fmt(from);
    const io = new IntersectionObserver((es) => {
      if (!es[0].isIntersecting) return; io.disconnect();
      const t0 = performance.now(), d = 1600;
      const step = (t) => { const p = Math.min(1, (t - t0) / d), e = 1 - Math.pow(1 - p, 3); el.textContent = fmt(from + (end - from) * e); if (p < 1) requestAnimationFrame(step); };
      requestAnimationFrame(step);
    });
    io.observe(el);
  });

  /* ---------- countdown ---------- */
  const start = new Date((window.SOULSKI || {}).start || "2027-02-01T09:00:00+05:30").getTime();
  const pad = (n) => String(n).padStart(2, "0");
  const cds = $$("[data-cd]");
  if (cds.length) {
    const tick = () => {
      cds.forEach((e) => {
        const box = e.closest("[data-cd-to]");
        const to = box ? new Date(box.dataset.cdTo).getTime() : start;
        const t = Math.max(0, to - Date.now()) / 1000;
        const v = { d: Math.floor(t / 86400), h: Math.floor((t % 86400) / 3600), m: Math.floor((t % 3600) / 60), s: Math.floor(t % 60) };
        const k = e.dataset.cd; e.textContent = k === "d" ? v.d : pad(v[k]);
      });
    };
    tick(); setInterval(tick, 1000);
  }

  /* ---------- activities filter ---------- */
  const tabs = $("[data-tabs]");
  if (tabs) {
    const btns = $$("button", tabs), groups = $$("[data-cat]");
    const show = (k) => {
      btns.forEach((b) => b.setAttribute("aria-selected", b.dataset.filter === k));
      groups.forEach((g) => (g.hidden = !!k && g.dataset.cat !== k));
      try { history.replaceState(null, "", k ? "?c=" + k : location.pathname); } catch (e) {}
    };
    btns.forEach((b) => b.addEventListener("click", () => show(b.dataset.filter)));
    show(tabs.dataset.active || "");
  }

  /* ---------- accordions: every <details> opens and closes smoothly ---------- */
  if (!RM && Element.prototype.animate) {
    $$("details").forEach((d) => {
      const s = $(":scope > summary", d);
      if (!s) return;
      let anim = null, fades = [];
      const shut = () => {   // height of the closed accordion: summary + padding + borders
        const cs = getComputedStyle(d);
        return s.offsetHeight + ["borderTopWidth", "borderBottomWidth", "paddingTop", "paddingBottom"].reduce((t, k) => t + parseFloat(cs[k]), 0);
      };
      s.addEventListener("click", (e) => {
        e.preventDefault();
        const from = d.offsetHeight;                 // read before cancelling, so a reversal starts where it is
        const opening = !d.open || d.classList.contains("closing");
        if (anim) anim.cancel();
        fades.forEach((f) => f.cancel()); fades = [];
        d.style.overflow = "hidden";
        if (opening) { d.classList.remove("closing"); d.open = true; } else d.classList.add("closing");
        const to = opening ? d.offsetHeight : shut();
        const body = [...d.children].filter((c) => c !== s);
        fades = body.map((c) => opening
          ? c.animate({ opacity: [0, 1], transform: ["translateY(-8px)", "none"] }, { duration: 480, delay: 90, easing: "cubic-bezier(.2,.7,.2,1)", fill: "backwards" })
          : c.animate({ opacity: [1, 0] }, { duration: 220, fill: "forwards" }));
        anim = d.animate({ height: [from + "px", to + "px"] }, { duration: Math.min(620, 280 + Math.abs(to - from) * 0.7), easing: "cubic-bezier(.2,.7,.2,1)" });
        anim.onfinish = () => {
          if (!opening) { d.open = false; d.classList.remove("closing"); }
          d.style.overflow = ""; anim = null;
          fades.forEach((f) => f.cancel()); fades = [];
        };
      });
    });
  }

  /* ---------- FAQ search ---------- */
  const fs = $("#faqsearch");
  if (fs) {
    const items = $$(".faq details"), groups = $$(".faqg"), none = $("#faqnone");
    fs.addEventListener("input", () => {
      const q = fs.value.trim().toLowerCase();
      items.forEach((d) => { const hit = !q || d.textContent.toLowerCase().includes(q); d.hidden = !hit; if (q && hit) d.open = true; });
      groups.forEach((g) => (g.hidden = !$$("details", g).some((d) => !d.hidden)));
      if (none) none.hidden = items.some((d) => !d.hidden);
    });
  }

  /* ---------- OTP boxes ---------- */
  const otp = $(".otp");
  if (otp) {
    const boxes = $$("input", otp), hidden = $("#id_code");
    const sync = () => (hidden.value = boxes.map((b) => b.value).join(""));
    const done = (f) => { if (hidden.value.length === boxes.length && !f.dataset.sent) send(f); };
    boxes.forEach((b, i) => {
      b.addEventListener("input", () => {
        const d = b.value.replace(/\D/g, "");
        if (d.length > 1) {
          // fast typing or one-time-code autofill dropped several digits into one box: spread them out
          d.split("").forEach((c, j) => { if (boxes[i + j]) boxes[i + j].value = c; });
          sync(); (boxes.find((x) => !x.value) || boxes[boxes.length - 1]).focus(); done(b.form); return;
        }
        b.value = d; sync();
        if (b.value && boxes[i + 1]) boxes[i + 1].focus();
        done(b.form);
      });
      b.addEventListener("keydown", (e) => { if (e.key === "Backspace" && !b.value && boxes[i - 1]) boxes[i - 1].focus(); });
      b.addEventListener("paste", (e) => {
        const d = (e.clipboardData.getData("text") || "").replace(/\D/g, "").slice(0, boxes.length);
        if (!d) return; e.preventDefault(); d.split("").forEach((c, j) => (boxes[j].value = c)); sync();
        (boxes[d.length] || boxes[boxes.length - 1]).focus();
        if (d.length === boxes.length) done(b.form);
      });
    });
    boxes[0].focus();
  }
  const wait = $("[data-wait]");
  if (wait) {
    let s = +wait.dataset.wait; const lab = wait.textContent;
    const t = setInterval(() => { s--; if (s <= 0) { clearInterval(t); wait.disabled = false; wait.textContent = lab; } else wait.textContent = `${lab} (${s}s)`; }, 1000);
    wait.disabled = true; wait.textContent = `${lab} (${s}s)`;
  }

  /* ---------- steppers (generic) ---------- */
  $$(".stepper").forEach((st) => {
    const inp = $("input", st), out = $("output", st), min = +(st.dataset.min || 0), max = +(st.dataset.max || 12);
    const [dec, inc] = $$("button", st);
    const set = (v) => { v = Math.max(min, Math.min(max, v)); inp.value = v; if (out) out.textContent = v; dec.disabled = v <= min; inc.disabled = v >= max; inp.dispatchEvent(new Event("change", { bubbles: true })); };
    dec.addEventListener("click", () => set(+inp.value - 1));
    inc.addEventListener("click", () => set(+inp.value + 1));
    set(+inp.value || min);
  });

  /* ---------- booking builder ---------- */
  const bf = $("#builder");
  if (bf) {
    const DATA = JSON.parse($("#bdata").textContent);
    const sum = $("#sumrows"), tot = $("#sumtotal"), dep = $("#sumdep"), send = $("#sendbtn");
    /* a choice is a checked radio on this step, or a hidden field carried over from another step */
    const val = (n) => {
      const c = bf.querySelector(`input[name="${n}"]:checked`); if (c) return c.value;
      const h = bf.querySelector(`input[type=hidden][name="${n}"], input[type=number][name="${n}"]`); return h ? h.value : "";
    };
    const calc = () => {
      const g = +val("guests") || 1;
      const pkg = val("package");
      let rows = [], total = 0, deposit = 0;
      const ws = $("#weekstep"), wk = val("week");
      const needsWeek = !!(pkg && DATA.packages[pkg] && DATA.packages[pkg].batch);
      if (ws) ws.hidden = !needsWeek;
      /* accommodation: only for a pass that allows it (the Festival Pass); twin sharing = half the room rate each, solo = the whole rate.
         On step 2 it is one radio, "acc" = "<room>:<shared|solo>" or "" for none; the other steps carry room and occupancy as hidden fields. */
      const ss = $("#staystep"), canStay = !!(pkg && DATA.packages[pkg] && DATA.packages[pkg].stay);
      const onAcc = !!bf.querySelector('input[name="acc"]');
      const [accRoom, accOcc] = onAcc ? val("acc").split(":") : [val("room"), val("occupancy")];
      const roomSlug = canStay ? accRoom || "" : "";
      const room = DATA.rooms[roomSlug], occ = accOcc === "solo" ? "solo" : "shared";
      if (ss) ss.hidden = !canStay;
      if (pkg && DATA.packages[pkg]) {
        const p = DATA.packages[pkg]; total += p.price * g; deposit += (room ? p.stayDeposit : p.deposit) * g;
        const when = needsWeek ? (wk ? ` · Week ${wk}` : " · choose your week") : "";
        rows.push(`<tr><td>${p.name}<small>${inr(p.price)} × ${g} pass${g > 1 ? "es" : ""}${when}</small></td><td>${inr(p.price * g)}</td></tr>`);
      }
      if (room) {
        const night = occ === "solo" ? room.rate : room.rate / 2, t = night * DATA.nights * g; total += t;
        rows.push(`<tr><td>${room.name} · ${occ === "solo" ? "single room" : "twin sharing"}<small>${inr(night)} × ${DATA.nights} nights × ${g} guest${g > 1 ? "s" : ""} · breakfast and dinner</small></td><td>${inr(t)}</td></tr>`);
        /* pre-sale: ₹ off each pass booked with accommodation, before the pre-sale date (client, 1 Dec 2026) */
        const off = pkg && DATA.packages[pkg] ? DATA.packages[pkg].stayOff || 0 : 0;
        if (off) {
          total -= off * g;
          rows.push(`<tr class="disc"><td>Pre-sale discount<small>${inr(off)} off × ${g} pass${g > 1 ? "es" : ""} booked with accommodation</small></td><td>−${inr(off * g)}</td></tr>`);
        }
      }
      /* step 2: one line confirming the accommodation chosen, for the whole group */
      const conf = $("#accconf");
      if (conf) {
        conf.hidden = !room;
        if (room) {
          const off = (DATA.packages[pkg] && DATA.packages[pkg].stayOff) || 0;
          conf.innerHTML = `<b>${room.name}, ${occ === "solo" ? "single room" : "twin sharing"}</b> for ${g} guest${g > 1 ? "s" : ""}: `
            + `<b>${inr((occ === "solo" ? room.rate : room.rate / 2) * DATA.nights * g)}</b> for ${DATA.nights} nights`
            + (off ? ` · ${inr(off * g)} pre-sale discount on your pass${g > 1 ? "es" : ""}` : "");
        }
      }
      Object.keys(DATA.activities).forEach((slug) => {
        const inp = bf.querySelector(`input[name="act_${slug}"]`), a = DATA.activities[slug];
        if (!inp) return;
        const row = inp.closest(".aopt");
        const inc = !!(a && pkg && (a.included || []).includes(pkg));
        /* extra hotel nights need accommodation: half the room rate per guest when sharing, the whole rate when solo */
        const noRoom = !!(a && a.room && !room);
        const zero = () => { inp.value = 0; const o = row && $("output", row); if (o) o.textContent = "0"; };
        if ((noRoom || inc) && +inp.value) zero();
        if (row) {
          row.classList.toggle("noroom", noRoom); row.classList.toggle("inc", inc);
          $$("button", row).forEach((b) => (b.disabled = inc || noRoom));
        }
        const n = +inp.value;
        if (row) row.classList.toggle("on", n > 0);
        if (n > 0 && a && a.night) {
          const nr = a.room && DATA.rooms[a.room], unit = nr ? (occ === "solo" ? nr.rate : nr.rate / 2) : a.price, t = unit * n * g; total += t;
          const how = nr ? (occ === "solo" ? " · single room" : " · twin sharing") : "";
          rows.push(`<tr><td>${a.name}<small>${inr(unit)} × ${g} guest${g > 1 ? "s" : ""} × ${n} night${n > 1 ? "s" : ""}${how}</small></td><td>${inr(t)}</td></tr>`);
        } else if (n > 0 && a) { total += a.price * n; rows.push(`<tr><td>${a.name}<small>${inr(a.price)} ${a.unit} × ${n}</small></td><td>${inr(a.price * n)}</td></tr>`); }
      });
      sum.innerHTML = rows.length ? `<table>${rows.join("")}</table>` : `<p class="empty-s">Choose a pass or add activities to see your total.</p>`;
      tot.textContent = inr(total);
      dep.textContent = deposit ? `Pay ${inr(deposit)} deposit to reserve · balance due ${DATA.balanceDays} days before` : "Activities are paid after we confirm your booking";
      if (send) send.disabled = !rows.length;
      /* pass counter: only how many Festival Passes are chosen */
      const pq = $("#pqty"); if (pq) pq.hidden = !pkg;
      const cart = $("#cart");
      if (cart) {
        const p = pkg && DATA.packages[pkg];
        cart.hidden = !p;
        if (p) { $("#cartn").textContent = g; $("#cartw").textContent = g > 1 ? `${p.name}es` : p.name; }
        $$("[data-cart]", cart).forEach((b) => (b.disabled = (+b.dataset.cart < 0 && g <= 1) || (+b.dataset.cart > 0 && g >= 12)));
      }
    };
    /* the counter's - / + press the step 1 pass stepper's own buttons, so both always show the same number */
    $$("[data-cart]").forEach((b) => b.addEventListener("click", () => {
      const st = $("#pqty .stepper"); if (st) $$("button", st)[+b.dataset.cart < 0 ? 0 : 1].click();
    }));
    /* keep Barfi above the cart bar */
    const cartEl = $("#cart");
    if (cartEl) { const fit = () => document.body.style.setProperty("--cart-h", cartEl.offsetHeight + "px"); fit(); addEventListener("resize", fit); }
    bf.addEventListener("change", calc); bf.addEventListener("input", calc); calc();
    /* Steps 1 and 2 keep their choices through a refresh (28 Nov 2026), e.g. 1 pass stays 1 pass:
       - every change is saved to the server in the background (the session draft every page is built from), and
       - a copy goes into this tab's sessionStorage at once, so even a refresh in the same instant as the click
         (before the save has landed) comes back with the latest choices, which are then saved again. */
    if (bf.dataset.save && (bf.dataset.step === "1" || bf.dataset.step === "2")) {
      const KEY = "soulskiBook" + bf.dataset.step;
      const snap = () => { const fd = new FormData(bf); fd.delete("csrfmiddlewaretoken"); return [...fd.entries()]; };
      const store = () => { try { sessionStorage.setItem(KEY, JSON.stringify(snap())); } catch (e) {} };
      let t = 0, dirty = false;
      const save = () => {
        clearTimeout(t); if (!dirty) return; dirty = false;
        const fd = new FormData(bf); fd.set("step", bf.dataset.step);
        fetch(bf.dataset.save, { method: "POST", body: fd, credentials: "same-origin", keepalive: true }).catch(() => { dirty = true; });
      };
      const changed = () => { store(); dirty = true; clearTimeout(t); t = setTimeout(save, 150); };
      // on a refresh, put back what this tab last had, then save it
      const nav = (performance.getEntriesByType && performance.getEntriesByType("navigation")[0]) || {};
      if (nav.type === "reload") {
        let saved = null; try { saved = JSON.parse(sessionStorage.getItem(KEY) || "null"); } catch (e) {}
        if (Array.isArray(saved)) {
          const vals = new Map(saved);
          $$("input, textarea", bf).forEach((el) => {
            if (!el.name || el.name === "csrfmiddlewaretoken" || !vals.has(el.name) && el.type !== "radio" && !el.name.startsWith("act_")) return;
            if (el.type === "radio") { if (vals.has(el.name)) el.checked = vals.get(el.name) === el.value && !el.disabled; }
            else if (el.type !== "hidden" || el.name.startsWith("act_")) el.value = vals.has(el.name) ? vals.get(el.name) : (el.name.startsWith("act_") ? "0" : el.value);
          });
          // keep each stepper's display and its - / + limits in step with the restored number
          $$(".stepper", bf).forEach((st) => {
            const inp = $("input", st), out = $("output", st), [dec, inc] = $$("button", st);
            const v = +inp.value || 0, min = +(st.dataset.min || 0), max = +(st.dataset.max || 12);
            if (out) out.textContent = v; if (dec) dec.disabled = v <= min; if (inc) inc.disabled = v >= max;
          });
          calc(); dirty = true; save();
        }
      }
      store();
      bf.addEventListener("change", changed); bf.addEventListener("input", changed);
      addEventListener("pagehide", save);
      bf.addEventListener("submit", () => { dirty = false; clearTimeout(t); });
    }
  }

  /* ---------- Book Now: check each step before it is sent (no page reload) ----------
     Anything missing is listed under the Continue / Book now button, grouped by guest; each item jumps to its field.
     The server checks everything again. */
  const ERR_ICON = '<svg class="ico" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7.5v5.5M12 16.5h.01"/></svg>';
  const checkStep = (form) => {
    const groups = [];   // [{title, items:[{label, el}]}]
    const add = (title, label, el, wrap) => {
      let g = groups.find((x) => x.title === title); if (!g) { g = { title, items: [] }; groups.push(g); }
      g.items.push({ label, el }); if (wrap) wrap.classList.add(wrap.classList.contains("popts") ? "pop-err" : "invalid");
    };
    const radio = (scope, name) => scope.querySelector(`input[name="${name}"]:checked`);
    // step 1: the week (when the pass needs one)
    const ws = $("#weekstep", form);
    if (ws && !ws.hidden && !radio(form, "week")) add("Your festival pass", "Choose your week", $("input[name=week]:not(:disabled)", ws) || ws, $(".popts", ws));
    // sign-in (step 3, signed out): a valid email
    const em = form.querySelector("#bs-email");
    if (em && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em.value.trim())) add("Sign in", "Enter a valid email address", em, em.closest(".field"));
    // step 3: every guest card
    $$(".gcard", form).forEach((card, i) => {
      const title = `Guest ${i + 1}`;
      const q = (suffix) => card.querySelector(`[name$="-${suffix}"]`);
      const need = (suffix, label, ok) => {
        const el = q(suffix); if (!el) return;
        const isRadio = el.type === "radio";
        const v = isRadio ? (card.querySelector(`[name$="-${suffix}"]:checked`) || {}).value || "" : el.value.trim();
        if (!v || (ok && !ok(v))) add(title, label, el, el.closest(".field"));
      };
      const range = (lo, hi) => (v) => /^\d+$/.test(v) && +v >= lo && +v <= hi;
      need("name", "Name");
      need("phone", "Mobile number", (v) => /^[\d+\-\s()]+$/.test(v) && v.replace(/\D/g, "").length >= 7 && v.replace(/\D/g, "").length <= 15);
      need("email", "Email address", (v) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v));
      need("gender", "Gender");
      need("sport", "Sport");
      need("level", "Skill level");
      need("age", "Age (5–90)", range(5, 90));
      need("weight_kg", "Weight (15–200 kg)", range(15, 200));
      need("height_cm", "Height (90–230 cm)", range(90, 230));
      need("dietary", "Dietary requirements");
    });
    return groups;
  };
  const showErrors = (form, groups) => {
    const nav = $(".bnav", form) || form;
    let box = $(".berr", form);
    if (!box) { box = document.createElement("div"); box.className = "berr"; box.setAttribute("role", "alert"); nav.after(box); }
    if (!groups.length) { box.hidden = true; box.innerHTML = ""; return; }
    const n = groups.reduce((t, g) => t + g.items.length, 0);
    box.innerHTML = `<p class="berr-h">${ERR_ICON}Please complete ${n === 1 ? "this field" : `these ${n} fields`} to continue</p>` +
      groups.map((g, gi) => `<div class="berr-g">${groups.length > 1 || g.title.startsWith("Guest") ? `<b>${g.title}</b>` : ""}<ul>${
        g.items.map((it, ii) => `<li><a href="#" data-g="${gi}" data-i="${ii}">${it.label}</a></li>`).join("")}</ul></div>`).join("");
    box.hidden = false;
    $$("a[data-g]", box).forEach((a) => a.addEventListener("click", (e) => {
      e.preventDefault();
      const el = groups[+a.dataset.g].items[+a.dataset.i].el;
      el.scrollIntoView({ behavior: RM ? "auto" : "smooth", block: "center" });
      setTimeout(() => el.focus({ preventScroll: true }), RM ? 0 : 350);
    }));
    box.scrollIntoView({ behavior: RM ? "auto" : "smooth", block: "nearest" });
  };
  $$("form#builder[method=post], .bsign form").forEach((form) => {
    form.addEventListener("submit", (e) => {
      $$(".invalid", form).forEach((x) => x.classList.remove("invalid")); $$(".pop-err", form).forEach((x) => x.classList.remove("pop-err"));
      const groups = checkStep(form);
      showErrors(form, groups);
      if (groups.length) { e.preventDefault(); return; }
      $$("button[type=submit]", form).forEach((b) => { b.disabled = true; });  // one send per click
    });
    // fixing a field clears its mark; the list refreshes once something has been flagged
    const recheck = (e) => {
      const f = e.target.closest(".field"); if (f) f.classList.remove("invalid");
      const p = e.target.closest(".pop-err"); if (p) p.classList.remove("pop-err");
      const box = $(".berr", form); if (box && !box.hidden) {
        $$(".invalid", form).forEach((x) => x.classList.remove("invalid")); $$(".pop-err", form).forEach((x) => x.classList.remove("pop-err"));
        showErrors(form, checkStep(form));
      }
    };
    form.addEventListener("change", recheck); form.addEventListener("input", recheck);
  });
  addEventListener("pageshow", () => $$("form#builder button[type=submit], .bsign form button[type=submit]").forEach((b) => { b.disabled = false; }));

  /* ---------- GSAP motion ---------- */
  const boot = () => {
    if (!window.gsap || !window.ScrollTrigger || RM) {
      $$(".day").forEach((d) => d.classList.add("on"));
      const li = $(".tl .line i"); if (li) li.style.height = "100%";
      return;
    }
    gsap.registerPlugin(ScrollTrigger);
    gsap.ticker.lagSmoothing(0);

    /* ink-in text */
    $$("[data-ink]").forEach((p) => {
      p.innerHTML = p.textContent.split(/(\s+)/).map((w) => (/^\s+$/.test(w) ? w : `<span class="w">${w}</span>`)).join("");
      gsap.fromTo($$(".w", p), { opacity: 0.18 }, { opacity: 1, stagger: 0.06, ease: "none", scrollTrigger: { trigger: p, start: "top 80%", end: "bottom 50%", scrub: true } });
    });
    /* timeline */
    if ($(".tl")) {
      gsap.to(".tl .line i", { height: "100%", ease: "none", scrollTrigger: { trigger: ".tl", start: "top 60%", end: "bottom 60%", scrub: true } });
      $$(".day").forEach((d) => {
        ScrollTrigger.create({ trigger: d, start: "top 62%", onEnter: () => d.classList.add("on"), onLeaveBack: () => d.classList.remove("on") });
      });
    }
    /* parallax on page heroes */
    $$(".ihero .bg img").forEach((img) => {
      gsap.fromTo(img, { scale: 1.12 }, { scale: 1, duration: 1.8, ease: "power3.out" });
      gsap.to(img.parentNode, { yPercent: 14, ease: "none", scrollTrigger: { trigger: img.closest(".ihero"), start: "top top", end: "bottom top", scrub: true } });
    });
    $$(".ihero .wrap > *").forEach((el, i) => gsap.from(el, { y: 34, opacity: 0, duration: 1, delay: 0.1 + i * 0.1, ease: "power3.out", clearProps: "transform,opacity" }));

    addEventListener("load", () => ScrollTrigger.refresh());
    if (document.fonts) document.fonts.ready.then(() => ScrollTrigger.refresh());
  };
  if (document.readyState === "complete") boot(); else addEventListener("DOMContentLoaded", boot);

  /* booking step boxes (30 Nov 2026): the labels shrink until none overflows its box, whatever the screen width or the
     phone's text size. All three share the smallest size so they stay even; CSS (container units) does most of it first. */
  const fitSteps = () => {
    const labels = $$(".bprog .bp-t");
    if (!labels.length) return;
    const bar = labels[0].closest(".bprog");
    bar.classList.remove("brk");
    labels.forEach((el) => (el.style.fontSize = ""));
    const over = (el) => el.scrollWidth > el.clientWidth + 0.5;
    let size = Math.min(...labels.map((el) => parseFloat(getComputedStyle(el).fontSize)));
    while (size > 10 && labels.some(over)) {
      size -= 0.5;
      labels.forEach((el) => (el.style.fontSize = size + "px"));
    }
    // still too long at a readable 10px (tiny phones, very large system text): let the long word hyphenate instead
    if (labels.some(over)) bar.classList.add("brk");
  };
  fitSteps();
  addEventListener("resize", fitSteps);
  if (document.fonts) document.fonts.ready.then(fitSteps);

  /* About (30 Nov 2026): the founder card is exactly the photo's shape (no crop, no side bars) and ends level with the
     story. Taller text needs a wider photo, so search for the photo width whose height matches the text column. */
  const fitFounder = () => {
    const g = $(".abox-g"), img = g && $(".fcard-ph.has-photo img", g);
    if (!img) return;
    g.classList.remove("fitted", "stack");
    if (matchMedia("(max-width:860px)").matches) return;   // phones stack in CSS
    const text = $(".abox-t", g), cap = $(".fcard figcaption", g);
    const ratio = (img.naturalWidth || 1000) / (img.naturalHeight || 1333);
    const want = (w) => { g.style.setProperty("--fw", w + "px"); return (text.offsetHeight - cap.offsetHeight) * ratio; };
    let lo = 220, hi = g.clientWidth * 0.62;
    for (let i = 0; i < 16; i++) {
      const w = (lo + hi) / 2;
      if (want(w) > w) lo = w; else hi = w;   // want: the photo width that fills the column's height at this width
    }
    const w = Math.round(lo);
    if (Math.abs(want(w) - w) > 3) { g.classList.add("stack"); return; }   // no side-by-side width fits exactly: stack, never crop
    g.classList.add("fitted");
  };
  fitFounder();
  addEventListener("resize", fitFounder);   // the window's width (and with it the text's height) is all that changes the fit
  if (document.fonts) document.fonts.ready.then(fitFounder);
  const fimg = $(".fcard-ph.has-photo img");
  if (fimg && !fimg.complete) fimg.addEventListener("load", fitFounder);

  /* Films (client, 1 Dec 2026): each card's muted loop loads and plays only while the card is on screen; a tap opens the full
     film with sound. Phones: the row glides slowly and endlessly sideways like a marquee (a copy of the cards follows the
     originals so it loops without a gap); it pauses while touched and carries on 2.5 s after a swipe.
     Reduced motion: covers only, nothing plays or moves by itself. */
  const vrow = $("[data-vids]");
  if (vrow) {
    const orig = $$(".vid-card", vrow), marquee = "IntersectionObserver" in window && !RM && orig.length > 1;
    if (marquee) orig.forEach((li) => {   // the copies are shown on phones only (CSS) and hidden from screen readers
      const c = li.cloneNode(true);
      c.classList.add("is-clone"); c.setAttribute("aria-hidden", "true");
      $(".vid-open", c).tabIndex = -1;
      vrow.appendChild(c);
    });
    const cards = $$(".vid-open", vrow);   // each card links to its Instagram reel (client, 6 Dec 2026)
    const play = (v) => { const p = v.play(); if (p && p.catch) p.catch(() => {}); };
    if ("IntersectionObserver" in window && !RM) {
      const vio = new IntersectionObserver((es) => es.forEach((e) => {
        const v = $("video", e.target);
        if (e.isIntersecting) { if (!v.getAttribute("src")) v.src = v.dataset.src; play(v); } else v.pause();
      }), { threshold: 0.5 });
      cards.forEach((c) => vio.observe(c));
    }
    if (marquee) {
      const SPEED = 24;   // pixels per second: a slow glide
      const phone = matchMedia("(max-width: 760px)"), items = $$(".vid-card", vrow);
      let inView = false, touching = false, wait = 0, pos = 0, last = 0, span = 0;
      const measure = () => { span = items[orig.length].offsetLeft - items[0].offsetLeft; };   // one full set of cards
      new IntersectionObserver((es) => { inView = es[0].isIntersecting; }, { threshold: 0.3 }).observe(vrow);
      ["pointerdown", "touchstart"].forEach((t) => vrow.addEventListener(t, () => { touching = true; }, { passive: true }));
      ["pointerup", "pointercancel", "touchend", "touchcancel"].forEach((t) => vrow.addEventListener(t, () => {
        touching = false; wait = Date.now() + 2500;
      }, { passive: true }));
      vrow.addEventListener("wheel", () => { wait = Date.now() + 2500; }, { passive: true });
      const tick = (t) => {
        requestAnimationFrame(tick);
        const dt = Math.min((t - last) / 1000, 0.05); last = t;
        const on = phone.matches;
        vrow.classList.toggle("marquee", on);   // no snapping while it glides
        if (!on || !inView || touching || document.hidden || Date.now() < wait) { pos = vrow.scrollLeft; return; }
        if (!span) measure();
        if (Math.abs(vrow.scrollLeft - pos) > 2) pos = vrow.scrollLeft;   // the guest moved it: carry on from there
        pos += SPEED * dt;
        if (span && pos >= span) pos -= span;   // the copies look identical, so jumping back one set is invisible
        vrow.scrollLeft = pos;
      };
      addEventListener("resize", () => { span = 0; });
      requestAnimationFrame(tick);
    }
  }
})();
