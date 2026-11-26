"""House date style (client request, 25 Nov 2026): ordinal days and full month names.

    1st February · Monday, 1st February · 1st–7th February 2027 · 28th February–2nd March

Never "Feb". `html=True` wraps the suffix in <sup class="ord"> for pages; leave it off for
plain text (emails, chatbot, attributes).
"""
from django.utils.html import format_html
from django.utils.safestring import mark_safe


def suffix(n):
    if 11 <= n % 100 <= 13:
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def ordinal(n, html=False):
    return format_html('{}<sup class="ord">{}</sup>', n, suffix(n)) if html else f"{n}{suffix(n)}"


def nice(d, weekday=False, year=False, month=True, html=False):
    """Monday, 1st February 2027 (each part optional)."""
    if not d:
        return ""
    out = str(ordinal(d.day, html))
    if month:
        out += f" {d:%B}"
    if year:
        out += f" {d:%Y}"
    if weekday:
        out = f"{d:%A}, {out}"
    return mark_safe(out) if html else out


def span(a, b, year=False, html=False):
    """1st–7th February · 28th February–2nd March (· 2027 when year=True)."""
    if not a or not b:
        return nice(a or b, year=year, html=html)
    same_month = (a.year, a.month) == (b.year, b.month)
    out = f"{nice(a, month=not same_month, year=year and a.year != b.year, html=html)}–{nice(b, year=year, html=html)}"
    return mark_safe(out) if html else out


def spans(pairs, year=False, html=False):
    """Several ranges in one month share it: 1st–7th & 5th–11th February 2027."""
    pairs = [(a, b) for a, b in pairs if a and b]
    if not pairs:
        return ""
    months = {(d.year, d.month) for p in pairs for d in p}
    if len(months) == 1:
        a0 = pairs[-1][1]
        out = " & ".join(f"{ordinal(a.day, html)}–{ordinal(b.day, html)}" for a, b in pairs) + f" {a0:%B}" + (f" {a0:%Y}" if year else "")
    else:
        out = " & ".join(str(span(a, b, year=year, html=html)) for a, b in pairs)
    return mark_safe(out) if html else out
