/* SOULSKI landing page: week tabs, booking form (stepper + live total), phone dock, video, UTM pass-through. */
(function () {
  var d = document, root = d.documentElement;
  root.classList.add('js');
  var $ = function (s, el) { return (el || d).querySelector(s); };
  var $$ = function (s, el) { return Array.prototype.slice.call((el || d).querySelectorAll(s)); };
  var inr = function (n) {
    var s = String(Math.round(n)), last = s.slice(-3), head = s.slice(0, -3);
    return '₹' + (head ? head.replace(/\B(?=(\d{2})+(?!\d))/g, ',') + ',' + last : last);
  };

  /* ---- week tabs (day-by-day plan) + form week stay in step ---- */
  var tabs = $$('.tabs [role=tab]');
  function showWeek(n, focus) {
    tabs.forEach(function (t) {
      var on = t.dataset.week === String(n);
      t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1;
      if (on && focus) t.focus();
    });
    $$('.days[data-panel]').forEach(function (p) { p.classList.toggle('on', p.dataset.panel === String(n)); });
    $$('[data-side]').forEach(function (p) { p.hidden = p.dataset.side !== String(n); });
    var r = $('.bform input[name=w][value="' + n + '"]'); if (r) r.checked = true;
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { showWeek(t.dataset.week); });
    t.addEventListener('keydown', function (e) {
      var k = e.key === 'ArrowRight' ? 1 : e.key === 'ArrowLeft' ? -1 : 0;
      if (k) { e.preventDefault(); showWeek(tabs[(i + k + tabs.length) % tabs.length].dataset.week, true); }
    });
  });
  if (tabs.length) showWeek(tabs[0].dataset.week);
  $$('.bform input[name=w]').forEach(function (r) { r.addEventListener('change', function () { showWeek(r.value); }); });

  /* ---- booking form: guest stepper + live total ---- */
  var form = $('.bform');
  if (form) {
    var g = $('#guests', form), price = +form.dataset.price, dep = +form.dataset.deposit;
    var min = +g.min || 1, max = +g.max || 12;
    var clamp = function (v) { v = parseInt(v, 10); return isNaN(v) ? min : Math.max(min, Math.min(max, v)); };
    var paint = function () {
      var n = clamp(g.value);
      $('[data-out=n]', form).textContent = n;
      $('[data-out=total]', form).textContent = inr(n * price);
      $('[data-out=deposit]', form).textContent = inr(n * dep);
      var p = $('[data-out=passes]', form); if (p) p.textContent = form.dataset.name + (n === 1 ? '' : 'es');  // 1 Festival Pass, 2 Festival Passes (as on Book Now)
      $('[data-step="-1"]', form).disabled = n <= min;
      $('[data-step="1"]', form).disabled = n >= max;
    };
    $$('[data-step]', form).forEach(function (b) {
      b.addEventListener('click', function () { g.value = clamp(+g.value + +b.dataset.step); paint(); });
    });
    g.addEventListener('input', paint);
    g.addEventListener('blur', function () { g.value = clamp(g.value); paint(); });
    paint();
  }

  /* ---- "Book this week" in the plan sidebar: scroll to the form with that week chosen (showWeek already did) ---- */

  /* ---- keep campaign tags (utm_*, gclid, fbclid) on every link to Book Now and in the form ---- */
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

  /* ---- analytics hook: every CTA click is pushed to dataLayer if a tag manager is on the page ---- */
  d.addEventListener('click', function (e) {
    var a = e.target.closest('[data-cta]');
    if (a && window.dataLayer) window.dataLayer.push({ event: 'soulski_cta', cta: a.dataset.cta });
  });
  if (form) form.addEventListener('submit', function () {
    if (window.dataLayer) window.dataLayer.push({ event: 'soulski_book_start', week: (new FormData(form)).get('w'), guests: (new FormData(form)).get('guests') });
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

  /* ---- phone dock: shows once the hero's pass card has scrolled away, hides over the form and the final CTA ---- */
  var dock = $('#dock');
  if (dock && 'IntersectionObserver' in window) {
    var seen = {};
    var targets = [$('.pass'), $('#book'), $('#go')].filter(Boolean);
    var io = new IntersectionObserver(function (es) {
      es.forEach(function (e) { seen[e.target.id || 'pass'] = e.isIntersecting; });
      var on = !seen.pass && !seen.book && !seen.go && window.scrollY > 200;
      dock.classList.toggle('on', on);
      dock.setAttribute('aria-hidden', !on);
      $('a', dock).tabIndex = on ? 0 : -1;
      d.body.classList.toggle('has-dock', true);
    }, { threshold: 0 });
    targets.forEach(function (t) { io.observe(t); });
  }
})();
