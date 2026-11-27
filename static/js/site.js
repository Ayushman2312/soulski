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
    const done = (f) => { if (hidden.value.length === boxes.length) f.requestSubmit ? f.requestSubmit() : f.submit(); };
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
        if (d.length === boxes.length) b.form.requestSubmit ? b.form.requestSubmit() : b.form.submit();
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
    const calc = () => {
      const g = +bf.guests.value || 1;
      const pkg = (bf.querySelector("input[name=package]:checked") || {}).value || "";
      let rows = [], total = 0, deposit = 0;
      const ws = $("#weekstep"), wk = (bf.querySelector("input[name=week]:checked") || {}).value || "";
      const needsWeek = !!(pkg && DATA.packages[pkg] && DATA.packages[pkg].batch);
      if (ws) ws.hidden = !needsWeek;
      /* accommodation: only for a pass that allows it (the Festival Pass); twin sharing = half the room rate each, solo = the whole rate */
      const ss = $("#staystep"), os = $("#occstep"), canStay = !!(pkg && DATA.packages[pkg] && DATA.packages[pkg].stay);
      const roomSlug = canStay ? ((bf.querySelector("input[name=room]:checked") || {}).value || "") : "";
      const room = DATA.rooms[roomSlug], occ = (bf.querySelector("input[name=occupancy]:checked") || {}).value || "shared";
      if (ss) ss.hidden = !canStay;
      if (os) os.hidden = !room;
      if (room) $$("[data-occ]", bf).forEach((el) => {
        el.textContent = inr((el.dataset.occ === "solo" ? room.rate : room.rate / 2) * DATA.nights);
      });
      if (pkg && DATA.packages[pkg]) {
        const p = DATA.packages[pkg]; total += p.price * g; deposit += (room ? p.stayDeposit : p.deposit) * g;
        const when = needsWeek ? (wk ? ` · Week ${wk}` : " · choose your week") : "";
        rows.push(`<tr><td>${p.name}<small>${inr(p.price)} × ${g} guest${g > 1 ? "s" : ""}${when}</small></td><td>${inr(p.price * g)}</td></tr>`);
      }
      if (room) {
        const night = occ === "solo" ? room.rate : room.rate / 2, t = night * DATA.nights * g; total += t;
        rows.push(`<tr><td>${room.name} · ${occ === "solo" ? "solo room" : "twin sharing"}<small>${inr(night)} × ${DATA.nights} nights × ${g} guest${g > 1 ? "s" : ""} · breakfast and dinner</small></td><td>${inr(t)}</td></tr>`);
      }
      $$(".aopt", bf).forEach((row) => {
        const inp = $("input", row), a = DATA.activities[row.dataset.slug];
        const inc = !!(a && pkg && (a.included || []).includes(pkg));
        /* extra hotel nights need accommodation: half the room rate per guest when sharing, the whole rate when solo */
        const noRoom = !!(a && a.room && !room);
        row.classList.toggle("noroom", noRoom);
        if (noRoom && +inp.value) { inp.value = 0; const o = $("output", row); if (o) o.textContent = "0"; }
        row.classList.toggle("inc", inc);
        $$("button", row).forEach((b) => (b.disabled = inc || noRoom));
        if (inc && +inp.value) { inp.value = 0; const o = $("output", row); if (o) o.textContent = "0"; }
        const n = +inp.value;
        row.classList.toggle("on", n > 0);
        if (n > 0 && a && a.night) {
          const nr = a.room && DATA.rooms[a.room], unit = nr ? (occ === "solo" ? nr.rate : nr.rate / 2) : a.price, t = unit * n * g; total += t;
          const how = nr ? (occ === "solo" ? " · solo room" : " · twin sharing") : "";
          rows.push(`<tr><td>${a.name}<small>${inr(unit)} × ${g} guest${g > 1 ? "s" : ""} × ${n} night${n > 1 ? "s" : ""}${how}</small></td><td>${inr(t)}</td></tr>`);
        } else if (n > 0 && a) { total += a.price * n; rows.push(`<tr><td>${a.name}<small>${inr(a.price)} ${a.unit} × ${n}</small></td><td>${inr(a.price * n)}</td></tr>`); }
      });
      sum.innerHTML = rows.length ? `<table>${rows.join("")}</table>` : `<p class="empty-s">Choose a pass or add activities to see your total.</p>`;
      tot.textContent = inr(total);
      dep.textContent = deposit ? `Pay ${inr(deposit)} deposit to reserve · balance due ${DATA.balanceDays} days before` : "Activities are paid after we confirm your booking";
      send.disabled = !rows.length;
    };
    bf.addEventListener("change", calc); bf.addEventListener("input", calc); calc();
  }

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

})();
