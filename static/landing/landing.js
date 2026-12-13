/* SOULSKI landing page. site.js (loaded first) runs the nav, accordions, countdown and the guest stepper, as on the
   website. This adds: the hero film, the week switch, the form's live summary, the inclusions tabs, the video, campaign tags, phone bar. */
(function () {
  var d = document;
  var $ = function (s, el) { return (el || d).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || d).querySelectorAll(s)); };
  var form = $('#book');

  /* ---- hero film, as on the home page (static/js/ui.js): 3 clips on desktop, 2 on tablets, 1 on phones ---- */
  var film = $('.h2o .hero-film');
  if (film && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    // same breakpoints as the poster <picture>; portrait tablets get the two clips trimmed to fit
    var PHONE = matchMedia('(max-width:640px)'), TABLET = matchMedia('(max-width:1199px)'), TALL = matchMedia('(orientation:portrait)');
    var pick = function () { return film.getAttribute('data-src-' + (PHONE.matches ? '1' : TABLET.matches ? (TALL.matches ? '2t' : '2') : '3')); };
    var load = function () {
      var src = pick();
      if (film.getAttribute('src') === src) return;
      film.classList.remove('on');
      film.src = src;
      film.load();
      var p = film.play();
      if (p && p.catch) p.catch(function () {});
    };
    film.addEventListener('playing', function () { film.classList.add('on'); });
    [PHONE, TABLET, TALL].forEach(function (m) { if (m.addEventListener) m.addEventListener('change', load); else m.addListener(load); });
    load();
  }

  /* ---- the week switch shows that week's days; the form's week follows, and the other way round ---- */
  var sw = $$('.wksw [data-week]');
  function showWeek(n) {
    n = String(n);
    sw.forEach(function (a) {
      var on = a.dataset.week === n;
      a.classList.toggle('on', on);
      if (on) a.setAttribute('aria-current', 'true'); else a.removeAttribute('aria-current');
    });
    $$('.lp-wk[data-panel]').forEach(function (p) { p.hidden = p.dataset.panel !== n; });
    $$('[data-more]').forEach(function (p) { p.hidden = p.dataset.more !== n; });
    $$('[data-sum]').forEach(function (p) { p.hidden = p.dataset.sum !== n; });
    var r = form && $('input[name=w][value="' + n + '"]', form); if (r) r.checked = true;
  }
  sw.forEach(function (a) { a.addEventListener('click', function (e) { e.preventDefault(); showWeek(a.dataset.week); }); });
  if (form) $$('input[name=w]', form).forEach(function (r) { r.addEventListener('change', function () { showWeek(r.value); }); });

  /* ---- booking form: the summary shows the pass, how many and the week chosen, no prices (site.js's stepper fires "change" on #guests) ---- */
  if (form) {
    var g = $('#guests', form);
    var paint = function () {
      var n = Math.max(1, Math.min(+g.max || 12, parseInt(g.value, 10) || 1));
      var p = $('input[name=package]:checked', form);
      $('[data-out=n]', form).textContent = n;
      $('[data-out=passes]', form).textContent = (p ? p.dataset.name : 'Pass') + (n === 1 ? '' : 'es');  // 1 Gold Pass, 2 Gold Passes (as on Book Now)
    };
    g.addEventListener('change', paint);
    $$('input[name=package]', form).forEach(function (r) { r.addEventListener('change', paint); });
    /* "Choose <pass>" on a pass card picks that pass in the form, then the link scrolls to it */
    $$('[data-pick]').forEach(function (a) {
      a.addEventListener('click', function () {
        var r = $('input[name=package][value="' + a.dataset.pick + '"]', form);
        if (r) { r.checked = true; paint(); }
      });
    });
    paint();
  }

  /* ---- inclusions & exclusions: one tab per pass (as on the home page) ---- */
  $$('[data-incx]').forEach(function (box) {
    var tabs = $$('[role=tab]', box), panes = $$('.incx-p', box);
    var pick = function (slug) {
      tabs.forEach(function (t) { t.setAttribute('aria-selected', String(t.dataset.p === slug)); });
      panes.forEach(function (p) { p.hidden = p.dataset.p !== slug; });
    };
    tabs.forEach(function (t) { t.addEventListener('click', function () { pick(t.dataset.p); }); });
    if (panes.length && panes.every(function (p) { return p.hidden; })) pick(panes[0].dataset.p);
  });

  /* ---- keep campaign tags (utm_*, gclid, fbclid, ref) on the form and every link to Book Now ---- */
  var q = new URLSearchParams(location.search), keep = [];
  q.forEach(function (v, k) { if (/^(utm_|gclid$|fbclid$|ref$)/.test(k)) keep.push([k, v]); });
  if (keep.length) {
    if (form) keep.forEach(function (p) {
      var i = d.createElement('input'); i.type = 'hidden'; i.name = p[0]; i.value = p[1]; form.appendChild(i);
    });
    $$('a[href^="http"]').forEach(function (a) {
      if (!/\/book\//.test(a.href)) return;
      var u = new URL(a.href); keep.forEach(function (p) { u.searchParams.set(p[0], p[1]); }); a.href = u.toString();
    });
  }

  /* ---- analytics hook: every CTA click goes to dataLayer when a tag manager is on the page ---- */
  d.addEventListener('click', function (e) {
    var a = e.target.closest('[data-cta]');
    if (a && window.dataLayer) window.dataLayer.push({ event: 'soulski_cta', cta: a.dataset.cta });
  });
  if (form) form.addEventListener('submit', function () {
    var f = new FormData(form);
    if (window.dataLayer) window.dataLayer.push({ event: 'soulski_book_start', week: f.get('w'), guests: f.get('guests') });
  });

  /* ---- video: load the player only when asked (keeps the page fast) ---- */
  var play = $('.film-play');
  if (play) play.addEventListener('click', function (e) {
    e.preventDefault();  // without JavaScript the link opens the video on YouTube
    var f = d.createElement('iframe');
    f.src = play.dataset.embed + (play.dataset.embed.indexOf('?') < 0 ? '?' : '&') + 'autoplay=1&rel=0&playsinline=1&modestbranding=1';
    f.title = play.dataset.title || 'Video';
    f.allow = 'autoplay; encrypted-media; picture-in-picture; fullscreen; web-share';
    f.referrerPolicy = 'strict-origin-when-cross-origin';
    f.allowFullscreen = true;
    play.replaceWith(f);
  });

  /* ---- phones: the Book now bar shows once the cover has gone, hides over the form and the closing band ---- */
  var dock = $('#dock');
  if (dock && 'IntersectionObserver' in window) {
    var seen = {}, targets = [$('.lp-hero'), form, $('#go')].filter(Boolean);
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { seen[targets.indexOf(e.target)] = e.isIntersecting; });
      var on = !seen[0] && !seen[1] && !seen[2] && window.scrollY > 200;
      dock.classList.toggle('on', on);
      dock.setAttribute('aria-hidden', String(!on));
      $('a', dock).tabIndex = on ? 0 : -1;
    }, { threshold: 0 });
    targets.forEach(function (t) { io.observe(t); });
  }
})();
