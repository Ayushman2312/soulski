/* SOULSKI homepage: intro gate, who-it's-for panels, activity rows, stay picker,
   and the six-arm snowflake that lights up per package. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const RM = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const root = document.documentElement;

  /* ================= intro: SOULSKI first ================= */
  const intro = $("#intro");
  const heroIn = () => {
    const kids = $$(".h2o .content .wrap > *");
    if (window.gsap && !RM) gsap.fromTo(kids, { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 1.1, stagger: 0.12, ease: "power3.out", clearProps: "transform" });
    else kids.forEach((k) => (k.style.opacity = 1));
  };
  if (intro) {
    // the entrance plays once per visit (browser tab session): refreshes, Back/Forward and
    // returning to the homepage go straight to the hero until the tab or browser is closed
    const seen = root.classList.contains("intro-seen");
    const skip = seen || !!location.hash || RM;
    if (skip) { intro.remove(); }
    else {
      try { sessionStorage.setItem("soulskiIntro", "seen"); } catch (e) {}
      try { history.scrollRestoration = "manual"; } catch (e) {}
      window.scrollTo(0, 0);
      root.classList.add("gate");
      const svg = $("svg", intro), word = $(".im-word", intro), text = $(".im-text", intro), tag = $(".im-tag", intro);
      let L = {};
      const layout = () => {
        // the svg's own box, not innerWidth: while the gate is up the scrollbar gutter is reserved
        const W = svg.clientWidth || innerWidth, H = svg.clientHeight || innerHeight, fs = Math.min(W * 0.2, H * 0.34);
        svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
        text.setAttribute("x", W / 2); text.setAttribute("y", H * 0.5); text.style.fontSize = fs + "px";
        tag.setAttribute("x", W / 2); tag.setAttribute("y", H * 0.5 + fs * 0.74); tag.style.fontSize = Math.max(10, fs * 0.075) + "px";
        L = { W, H, fs };
      };
      layout();
      if (document.fonts) document.fonts.ready.then(layout);
      let gone = false;
      const onResize = () => { if (!gone) layout(); };
      addEventListener("resize", onResize);

      const block = (e) => { if (!gone && e.cancelable) e.preventDefault(); };
      const cleanup = () => {
        removeEventListener("wheel", onWheel); removeEventListener("touchmove", onTouch); removeEventListener("keydown", onKey); removeEventListener("resize", onResize);
      };
      const finish = () => {
        cleanup(); root.classList.remove("gate"); intro.remove(); heroIn();
        if (window.ScrollTrigger) ScrollTrigger.refresh();
      };
      /* Browsers cap how large they will draw text (Chrome stops at ~8000 device px). On 2x/3x
         screens (MacBooks, phones) a 95x zoom of the word passes that cap: the letters stop growing
         while the zoom keeps moving them, so the L slides sideways right as you go through it.
         So the L is also drawn as plain rectangles (stem + foot), measured from the real glyph,
         and the text is dropped once the other letters have left the screen. Rectangles have no cap. */
      // one glyph in the intro's own font, drawn q times larger so edges can be read to a fraction of a pixel
      const glyph = (ch, q) => {
        const fs = L.fs * q, cs = getComputedStyle(text), pad = Math.ceil(fs * 0.3);
        const w = Math.ceil(fs * 1.3) + pad * 2, h = Math.ceil(fs * 1.6), base = Math.round(h * 0.75);
        const c = document.createElement("canvas"); c.width = w; c.height = h;
        const g = c.getContext("2d", { willReadFrequently: true });
        g.font = `${cs.fontStyle} ${cs.fontWeight} ${fs}px ${cs.fontFamily}`;
        g.fillText(ch, pad, base);
        const m = g.measureText(ch), px = g.getImageData(0, 0, w, h).data;
        return { w, h, base, a: (cx, cy) => px[(cy * w + cx) * 4 + 3] / 255,
          ux: (cx) => (cx - pad) / q, uy: (cy) => (cy - base) / q,
          asc: m.fontBoundingBoxAscent, desc: m.fontBoundingBoxDescent };
      };
      // first run of ink along a line, with anti-aliased edges turned into sub-pixel positions
      const span = (n, f) => {
        let i = 0; while (i < n && f(i) === 0) i++;
        if (i >= n) return null;
        const l = i + 1 - f(i); i++;
        while (i < n && f(i) === 1) i++;
        return { l, r: i + (i < n ? f(i) : 0) };
      };
      const lastSpan = (n, f) => { const s = span(n, (i) => f(n - 1 - i)); return s && { l: n - s.r, r: n - s.l }; };
      // the L as rectangles, in user units from its pen position (x) and baseline (y)
      const shapeOf = (ch) => {
        const q = Math.max(1, Math.min(4, 1000 / L.fs)), G = glyph(ch, q);
        const stem = span(G.w, (cx) => G.a(cx, Math.round(G.base - L.fs * q * 0.3)));
        if (!stem) return null;
        const sc = Math.round((stem.l + stem.r) / 2), v = span(G.h, (cy) => G.a(sc, cy));
        const pc = Math.min(G.w - 1, Math.round(stem.r + (stem.r - stem.l) * 0.6));
        const fv = span(G.h, (cy) => G.a(pc, cy));
        const rects = [{ x0: G.ux(stem.l), x1: G.ux(stem.r), y0: G.uy(v.l), y1: G.uy(v.r) }];
        let midTop = v.l, midBot = v.r;
        if (fv && fv.l > v.l + (v.r - v.l) * 0.4) {   // a foot, not the next stroke of a wider letter
          const fr = lastSpan(G.w, (cx) => G.a(cx, Math.round((fv.l + v.r) / 2)));
          rects.push({ x0: G.ux(stem.l), x1: G.ux(fr.r), y0: G.uy(fv.l), y1: G.uy(v.r) });
          midBot = fv.l;
        }
        return { rects, cx: G.ux((stem.l + stem.r) / 2), cy: G.uy((midTop + midBot) / 2), asc: G.asc, desc: G.desc };
      };
      // horizontal ink extent of a glyph, from its pen position
      const inkX = (ch) => {
        const G = glyph(ch, 1), col = (cx) => { for (let cy = 0; cy < G.h; cy++) if (G.a(cx, cy) > 0) return 1; return 0; };
        let l = 0, r = G.w - 1;
        while (l < G.w && !col(l)) l++;
        while (r > l && !col(r)) r--;
        return l < G.w ? { l: G.ux(l), r: G.ux(r + 1) } : null;
      };
      const go = (e) => {
        block(e || {});
        if (gone) return; gone = true;
        if (!window.gsap) { intro.style.transition = "opacity .8s"; intro.style.opacity = 0; setTimeout(finish, 800); return; }
        // fly through the vertical stem of the "L" (it sits almost dead centre in SOULSKI).
        // The zoom is magnified ~95x, so the anchor must be the stem's true centre: half a pixel off
        // and the stem opens lopsided, so it is measured from the real glyph, not guessed.
        let x = L.W / 2, y = L.H / 2, dropAt = Infinity, fadeFrom = Infinity;
        try {
          const str = text.textContent, li = str.indexOf("L"), ii = str.lastIndexOf("I");
          const k = li >= 0 ? li : ii;
          const sh = k >= 0 ? shapeOf(str[k]) : null;
          if (sh) {
            const ex = text.getExtentOfChar(k), x0 = text.getStartPositionOfChar(k).x;
            const by = ex.y + ex.height * sh.asc / (sh.asc + sh.desc);   // the glyph's baseline in the svg
            x = x0 + sh.cx; y = by + sh.cy;
            sh.rects.forEach((r) => {
              const el = document.createElementNS("http://www.w3.org/2000/svg", "rect");
              el.setAttribute("x", x0 + r.x0); el.setAttribute("y", by + r.y0);
              el.setAttribute("width", r.x1 - r.x0); el.setAttribute("height", r.y1 - r.y0);
              el.setAttribute("fill", "#000"); word.appendChild(el);
            });
            // the text can go once its neighbours are off screen; at scale s a point p sits at x + s(p - x)
            let sx = 1;
            const prev = k > 0 && inkX(str[k - 1]), next = k < str.length - 1 && inkX(str[k + 1]);
            if (prev) { const p = text.getStartPositionOfChar(k - 1).x + prev.r; if (p < x) sx = Math.max(sx, x / (x - p)); else sx = Infinity; }
            if (next) { const p = text.getStartPositionOfChar(k + 1).x + next.l; if (p > x) sx = Math.max(sx, (L.W - x) / (p - x)); else sx = Infinity; }
            sx *= 1.04;
            // never let the text itself get near the browser's size cap: on big Retina screens
            // the neighbours fade out just before it instead
            const sLim = 6000 / (L.fs * (devicePixelRatio || 1));
            if (sx <= sLim) dropAt = sx; else { dropAt = sLim; fadeFrom = sLim * 0.7; }
          } else if (k >= 0) {
            const ex = text.getExtentOfChar(k); x = ex.x + L.fs * 0.15; y = ex.y + ex.height * 0.45;
          }
        } catch (err) {}
        // a pure zoom about that point: the stem never moves sideways, it just grows evenly
        // in both directions until it fills the screen
        const z = { p: 0 };
        let dropped = false;
        const zoom = () => {
          const s = 1 + 94 * z.p;
          word.setAttribute("transform", `matrix(${s} 0 0 ${s} ${x - s * x} ${y - s * y})`);
          if (dropped) return;
          if (s >= dropAt) { text.style.display = "none"; dropped = true; }
          else if (s > fadeFrom) text.style.opacity = 1 - (s - fadeFrom) / (dropAt - fadeFrom);
        };
        gsap.timeline({ onComplete: finish })
          .to(tag, { opacity: 0, duration: 0.35, ease: "power1.out" }, 0)
          .to([".intro .cue", ".intro .corner"], { opacity: 0, duration: 0.3 }, 0)
          .to(z, { p: 1, duration: 1.8, ease: "expo.in", onUpdate: zoom }, 0.12)
          .fromTo([".h2o .bg img", ".h2o .bg video"], { scale: 1.22 }, { scale: 1, duration: 2.3, ease: "power3.out" }, 0.25)
          .to(intro, { opacity: 0, duration: 0.5, ease: "power1.inOut" }, 1.55);
      };
      const onWheel = (e) => { if (e.deltaY > 0) go(e); else block(e); };
      const onTouch = (e) => go(e);
      const onKey = (e) => { if ([" ", "ArrowDown", "PageDown", "Enter", "Spacebar"].includes(e.key)) go(e); };
      addEventListener("wheel", onWheel, { passive: false });
      addEventListener("touchmove", onTouch, { passive: false });
      addEventListener("keydown", onKey);
      intro.addEventListener("pointerdown", go);
      intro.addEventListener("click", go);
    }
  }

  /* ================= hero film: 3 clips on desktop, 2 on tablets, 1 on phones ================= */
  const film = $(".h2o .hero-film");
  if (film && !RM) {
    // same breakpoints as the poster <picture> in home.html; portrait tablets get the two clips trimmed to fit
    const PHONE = matchMedia("(max-width:640px)"), TABLET = matchMedia("(max-width:1199px)"), TALL = matchMedia("(orientation:portrait)");
    const pick = () => film.getAttribute("data-src-" + (PHONE.matches ? "1" : TABLET.matches ? (TALL.matches ? "2t" : "2") : "3"));
    const load = () => {
      const src = pick();
      if (film.getAttribute("src") === src) return;
      film.classList.remove("on");
      film.src = src;
      film.load();
      const p = film.play();
      if (p && p.catch) p.catch(() => {});
    };
    film.addEventListener("playing", () => film.classList.add("on"));
    [PHONE, TABLET, TALL].forEach((m) => m.addEventListener ? m.addEventListener("change", load) : m.addListener(load));
    load();
  }

  /* ================= activities: photo follows the cursor ================= */
  const peek = $(".peek");
  if (peek && matchMedia("(hover: hover)").matches) {
    const img = $("img", peek); let raf = 0;
    $$(".arow").forEach((r) => {
      r.addEventListener("mouseenter", () => { img.src = r.dataset.img; peek.classList.add("on"); });
      r.addEventListener("mouseleave", () => peek.classList.remove("on"));
      r.addEventListener("mousemove", (e) => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => { peek.style.left = e.clientX + "px"; peek.style.top = e.clientY + "px"; }); });
    });
  }

  /* ================= stay picker ================= */
  const stay = $("[data-stay]");
  if (stay) {
    const rows = $$(".srow", stay), imgs = $$(".big img", stay), cap = $("#staycap");
    const pick = (i) => {
      rows.forEach((r) => { const on = +r.dataset.i === i; r.classList.toggle("on", on); r.setAttribute("aria-pressed", on); if (on) cap.textContent = r.dataset.cap; });
      imgs.forEach((im) => im.classList.toggle("on", +im.dataset.i === i));
    };
    rows.forEach((r) => { r.addEventListener("click", () => pick(+r.dataset.i)); r.addEventListener("mouseenter", () => pick(+r.dataset.i)); });
  }

  /* ================= the week: sticky day navigator ================= */
  const dnav = $("[data-daynav]");
  if (dnav) {
    const links = $$("a", dnav), targets = links.map((a) => document.getElementById(a.hash.slice(1))).filter(Boolean);
    let cur = -1, tick = false;
    const mark = () => {
      const y = innerHeight * 0.4;
      let i = 0;
      targets.forEach((t, k) => { if (t.getBoundingClientRect().top < y) i = k; });
      if (i === cur) return; cur = i;
      links.forEach((a, k) => a.classList.toggle("on", k === i));
      const a = links[i];
      dnav.scrollTo({ left: a.offsetLeft - (dnav.clientWidth - a.offsetWidth) / 2, behavior: RM ? "auto" : "smooth" });
    };
    addEventListener("scroll", () => { if (!tick) { tick = true; requestAnimationFrame(() => { tick = false; mark(); }); } }, { passive: true });
    mark();
  }

  /* ================= Week 1 / Week 2 switch: land back on the itinerary after switching ================= */
  if (location.hash && $(".wksw, [data-pack]")) {
    const t = document.getElementById(location.hash.slice(1));
    if (t) {
      const go = () => t.scrollIntoView({ block: "start", behavior: "auto" });
      requestAnimationFrame(go);
      addEventListener("load", go, { once: true });
    }
  }

  /* ================= things to carry: ticks are remembered on this device ================= */
  const pack = $("[data-pack]");
  if (pack) {
    const KEY = "soulskiPacked";
    let done = {};
    try { done = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
    $$("input[data-k]", pack).forEach((box) => {
      box.checked = !!done[box.dataset.k];
      box.addEventListener("change", () => {
        if (box.checked) done[box.dataset.k] = 1; else delete done[box.dataset.k];
        try { localStorage.setItem(KEY, JSON.stringify(done)); } catch (e) {}
      });
    });
  }

  /* ================= terms: open / close every section ================= */
  const allBtn = $("[data-terms-all]");
  if (allBtn) {
    const secs = $$(".tsec");
    const sync = () => { const open = secs.every((d) => d.open); allBtn.textContent = open ? "Close all" : "Open all"; allBtn.setAttribute("aria-pressed", open); };
    allBtn.addEventListener("click", () => { const open = !secs.every((d) => d.open); secs.forEach((d) => { d.classList.remove("closing"); d.open = open; }); sync(); });
    secs.forEach((d) => d.addEventListener("toggle", sync));
    // a link to #section-N opens that section
    const openHash = () => {
      const t = location.hash && document.getElementById(location.hash.slice(1));
      if (t && t.classList.contains("tsec")) { t.open = true; requestAnimationFrame(() => t.scrollIntoView({ block: "start" })); }
    };
    openHash();
    addEventListener("hashchange", openHash);
  }

  /* ================= home: inclusions & exclusions tabs ================= */
  const incx = $("[data-incx]");
  if (incx) {
    const tabs = $$("[role=tab]", incx), panes = $$(".incx-p", incx);
    const show = (slug) => {
      tabs.forEach((t) => t.setAttribute("aria-selected", t.dataset.p === slug));
      panes.forEach((p) => (p.hidden = p.dataset.p !== slug));
    };
    tabs.forEach((t) => t.addEventListener("click", () => show(t.dataset.p)));
  }

  /* ================= ask Barfi ================= */
  $$("[data-open-chat]").forEach((b) => b.addEventListener("click", () => { const c = $("#chat"); if (c && c.classList.contains("off")) $("#buddy").click(); }));

  /* ================= six arms ================= */
  const six = $(".six");
  if (six) {
    const labels = $$(".pl", six), tabs = $$(".pswitch button", six), price = $("#pprice"), fbArms = $$("svg.fb .arm", six), ex = $$("[data-ex]", six);
    const flakeBox = $("#six-flake"), canvas = $("canvas", flakeBox);
    const state = labels.map(() => 1);   // 1 = arm lit, 0 = dim
    let current = "";
    const setPkg = (slug, animate = true) => {
      current = slug;
      let count = 0;
      labels.forEach((l, i) => {
        const on = l.dataset.pk.split(" ").includes(slug);
        l.classList.toggle("off", !on); state[i] = on ? 1 : 0; if (on) count++;
        if (fbArms[i]) fbArms[i].classList.toggle("off", !on);
      });
      tabs.forEach((t) => t.setAttribute("aria-selected", t.dataset.pk === slug));
      ex.forEach((e) => (e.hidden = e.dataset.ex !== slug));
      const t = tabs.find((x) => x.dataset.pk === slug);
      if (t && price) price.innerHTML = `${t.dataset.name}<b>${t.dataset.was ? `<s>${t.dataset.was}</s> ` : ""}${t.dataset.price}</b>per person · covers ${count} of ${labels.length} arms`;
      if (animate && window.gsap && !RM) gsap.fromTo(labels.filter((l) => !l.classList.contains("off")), { y: 8 }, { y: 0, duration: 0.5, stagger: 0.05, ease: "power2.out" });
    };
    tabs.forEach((t) => t.addEventListener("click", () => setPkg(t.dataset.pk)));
    setPkg((tabs.find((t) => t.getAttribute("aria-selected") === "true") || tabs[tabs.length - 1]).dataset.pk, false);

    /* labels arrive one by one */
    if (window.IntersectionObserver && !RM) {
      labels.forEach((l) => (l.style.transform = "translateY(20px)"));
      const io = new IntersectionObserver((es) => {
        if (!es[0].isIntersecting) return; io.disconnect();
        labels.forEach((l, i) => setTimeout(() => { l.style.transition = "opacity .5s, transform .8s cubic-bezier(.2,.7,.2,1)"; l.style.transform = "none"; }, 120 * i));
      }, { threshold: 0.25 });
      io.observe(six);
    }

    /* Tilt control for phones and tablets (not desktops): the device's gyroscope steers the flake.
       x / y run from -1 to 1, measured from the way the device was held when tilting started. */
    const tilt = {
      on: false, x: 0, y: 0,
      handheld: matchMedia("(hover: none) and (pointer: coarse)").matches || (navigator.maxTouchPoints > 1 && /Mac/.test(navigator.platform || "")),
    };
    const svgFb = $("svg.fb", flakeBox);
    if (tilt.handheld && !RM && "DeviceOrientationEvent" in window && flakeBox) {
      const RANGE = 35;                      // degrees of tilt for full movement
      let base = null;
      const clamp = (v) => Math.max(-1, Math.min(1, v));
      const onOrient = (e) => {
        if (e.gamma == null || e.beta == null) return;
        const ang = (screen.orientation && screen.orientation.angle) || window.orientation || 0;
        let x = e.gamma, y = e.beta;         // portrait: gamma = left/right, beta = forward/back
        if (ang === 90) { x = e.beta; y = -e.gamma; }
        else if (ang === -90 || ang === 270) { x = -e.beta; y = e.gamma; }
        else if (ang === 180) { x = -e.gamma; y = -e.beta; }
        if (!base) base = { x, y };
        base.x += (x - base.x) * 0.004;     // slowly re-centre if the user settles into a new grip
        base.y += (y - base.y) * 0.004;
        tilt.x = clamp((x - base.x) / RANGE);
        tilt.y = clamp((y - base.y) / RANGE);
        if (!tilt.on) { tilt.on = true; flakeBox.classList.add("tilting"); }
        if (svgFb && !flakeBox.classList.contains("gl"))   // no WebGL: tilt the flat fallback instead
          svgFb.style.transform = `perspective(600px) rotateY(${tilt.x * 28}deg) rotateX(${-tilt.y * 22}deg) translate(${tilt.x * 6}%, ${tilt.y * 6}%)`;
      };
      let listening = false;
      const listen = () => {
        if (listening) return; listening = true;
        addEventListener("deviceorientation", onOrient);
        addEventListener("orientationchange", () => (base = null));
      };
      listen();                              // Android and most tablets: data flows straight away
      const ask = window.DeviceOrientationEvent.requestPermission;
      // iPhone / iPad: motion access needs a tap first, so offer a button if nothing has arrived after a second
      if (typeof ask === "function") setTimeout(() => {
        if (tilt.on) return;
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "tiltbtn";
        btn.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M3 9c-1.2 2-1.2 4 0 6M21 9c1.2 2 1.2 4 0 6"/></svg><span>Tap, then tilt your phone</span>';
        flakeBox.appendChild(btn);
        const enable = () => ask.call(window.DeviceOrientationEvent).then((s) => {
          if (s === "granted") { listen(); btn.remove(); try { sessionStorage.setItem("tiltOK", "1"); } catch (e) {} }
          else btn.querySelector("span").textContent = "Motion access is off";
        }).catch(() => btn.remove());
        btn.addEventListener("click", enable);
        let seen = false; try { seen = sessionStorage.getItem("tiltOK") === "1"; } catch (e) {}
        if (seen) addEventListener("touchend", enable, { once: true });   // already allowed this visit: no prompt, just re-arm
        const gone = setInterval(() => { if (tilt.on) { btn.remove(); clearInterval(gone); } }, 500);
      }, 1000);
    }

    /* 3D snowflake: one material per arm so each can light up on its own */
    const build = () => {
      if (!window.THREE || !canvas) return;
      let r;
      try { r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true }); } catch (e) { return; }
      const T = THREE;
      r.setPixelRatio(Math.min(2, devicePixelRatio || 1));
      const sc = new T.Scene(), cam = new T.PerspectiveCamera(32, 1, 0.1, 50); cam.position.set(0, 0, 8.4);
      sc.add(new T.HemisphereLight(0xf2f3ee, 0x24453a, 1.05));
      const dl = new T.DirectionalLight(0xf6e2b4, 1.35); dl.position.set(3, 4, 5); sc.add(dl);
      const pl = new T.PointLight(0xb9d3c6, 1.6, 20); pl.position.set(-3, -2, 4); sc.add(pl);
      const ON = new T.Color(0xf4f6f1), OFF = new T.Color(0x2e5848), GOLD = new T.Color(0xd6be8a), DARK = new T.Color(0x0a1612);
      const fl = new T.Group(), mats = [];
      const rod = (p, m, a, b, rad) => {
        const v = new T.Vector3().subVectors(b, a), Lh = v.length(), mesh = new T.Mesh(new T.CylinderGeometry(rad, rad, Lh, 24), m);
        mesh.position.copy(a).add(b).multiplyScalar(0.5); mesh.quaternion.setFromUnitVectors(new T.Vector3(0, 1, 0), v.normalize()); p.add(mesh);
        const s = new T.Mesh(new T.SphereGeometry(rad, 24, 16), m); s.position.copy(b); p.add(s);
      };
      for (let i = 0; i < 6; i++) {
        const m = new T.MeshStandardMaterial({ color: ON.clone(), metalness: 0.42, roughness: 0.18, emissive: DARK.clone(), transparent: true, opacity: 1 });
        mats.push(m);
        const g = new T.Group(), o = new T.Vector3(0, 0.22, 0), tip = new T.Vector3(0, 2, 0), v = new T.Vector3(0, 1.55, 0);
        rod(g, m, o, tip, 0.095); rod(g, m, v, new T.Vector3(-0.37, 1.85, 0), 0.095); rod(g, m, v, new T.Vector3(0.37, 1.85, 0), 0.095);
        g.rotation.z = -(i * Math.PI) / 3;      // arm 1 up, then clockwise, matching the labels around it
        fl.add(g);
      }
      const coreMat = new T.MeshStandardMaterial({ color: 0xd6be8a, metalness: 0.6, roughness: 0.25 });
      fl.add(new T.Mesh(new T.SphereGeometry(0.24, 32, 20), coreMat));
      sc.add(fl);
      let mx = 0, my = 0, vis = true; const t0 = performance.now(); const pulse = mats.map(() => 0); let prev = state.slice();
      if (!tilt.handheld) addEventListener("pointermove", (e) => { mx = e.clientX / innerWidth - 0.5; my = e.clientY / innerHeight - 0.5; }, { passive: true });
      const size = () => { const w = canvas.clientWidth, h = canvas.clientHeight; if (!w) return; r.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); };
      size(); new ResizeObserver(size).observe(canvas);
      new IntersectionObserver((e) => (vis = e[0].isIntersecting)).observe(canvas);
      flakeBox.classList.add("gl");
      const loop = (t) => {
        requestAnimationFrame(loop); if (!vis) return;
        const s = (t - t0) / 1000;
        state.forEach((on, i) => {
          if (on && !prev[i]) pulse[i] = 1;          // an arm just switched on: flash it gold
          const m = mats[i];
          m.color.lerp(on ? ON : OFF, 0.12);
          m.opacity += ((on ? 1 : 0.38) - m.opacity) * 0.12;
          pulse[i] *= 0.93;
          m.emissive.copy(DARK).lerp(GOLD, pulse[i] * 0.85);
        });
        prev = state.slice();
        if (tilt.on) {
          // phones and tablets: the flake leans and drifts the way the device is tilted
          fl.rotation.y += (Math.sin(s * 0.5) * 0.08 + tilt.x * 0.55 - fl.rotation.y) * 0.1;
          fl.rotation.x += (tilt.y * 0.45 - fl.rotation.x) * 0.1;
          fl.position.x += (tilt.x * 0.4 - fl.position.x) * 0.1;
          fl.position.y += (-tilt.y * 0.4 - fl.position.y) * 0.1;
        } else {
          fl.rotation.y += ((RM ? 0 : Math.sin(s * 0.5) * 0.28) + mx * 0.5 - fl.rotation.y) * 0.06;
          fl.rotation.x += ((RM ? 0 : Math.cos(s * 0.4) * 0.08) + my * 0.35 - fl.rotation.x) * 0.06;
        }
        r.render(sc, cam);
      };
      requestAnimationFrame(loop);
    };
    if (window.THREE) build(); else addEventListener("load", build);
  }
})();
