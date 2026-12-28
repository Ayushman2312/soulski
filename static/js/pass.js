/* The event passes page, /pass (28 Dec 2026): live summary, "choose at least one", and the terms popup.
   The − / + buttons themselves are the site's generic stepper (site.js); a quantity can also be typed. */
(() => {
  const $ = (s, el = document) => el.querySelector(s), $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const inr = (n) => "₹" + Number(n).toLocaleString("en-IN");

  /* ---- step 1: quantities → summary ---- */
  const form = $("#passform"), sum = $("#passsum");
  if (form && sum) {
    const render = () => {
      let total = 0, count = 0;
      $$(".pass-card", form).forEach((card) => {
        const qty = Math.max(0, Math.floor(+$(".stepper input", card).value || 0)), line = qty * +card.dataset.price;
        const row = $(`[data-row="${card.dataset.pass}"]`, sum);
        card.classList.toggle("on", qty > 0);
        row.hidden = !qty; $("[data-q]", row).textContent = qty; $("[data-t]", row).textContent = inr(line);
        total += line; count += qty;
      });
      $("[data-total]", sum).textContent = inr(total);
      $("[data-empty]", sum).hidden = count > 0;
      $("button[type=submit]", form).disabled = !count;
    };
    form.addEventListener("change", render);
    $$(".stepper", form).forEach((st) => {
      const inp = $("input", st), dec = $("button", st);
      inp.addEventListener("input", () => { dec.disabled = !(+inp.value > 0); render(); });
      inp.addEventListener("focus", () => inp.select());
      inp.addEventListener("blur", () => { inp.value = Math.max(0, Math.floor(+inp.value || 0)); dec.disabled = !+inp.value; render(); });
    });
    addEventListener("pageshow", render);  // Back brings the last quantities back
    render();
  }

  /* ---- step 2: the terms popup, and one send per click ---- */
  $$("[data-terms]").forEach((b) => b.addEventListener("click", () => document.getElementById(b.dataset.terms).showModal()));
  $$(".pass-dlg").forEach((d) => {
    d.addEventListener("click", (e) => {
      const agree = e.target.closest("[data-agree]");
      if (agree) document.getElementById(agree.dataset.agree).checked = true;
      if (agree || e.target.closest("[data-close]") || e.target === d) d.close();  // e.target === d: the backdrop
    });
  });
  const details = $("#passdetails");
  if (details) {
    const btn = $("button[type=submit]", details);
    details.addEventListener("submit", () => { btn.disabled = true; });
    addEventListener("pageshow", () => { btn.disabled = false; });
  }
})();
