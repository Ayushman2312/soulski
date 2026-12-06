import re

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from core import dates

register = template.Library()


@register.filter
def inr(value):
    """12500 -> ₹12,500 ; 125000 -> ₹1,25,000 (Indian grouping)."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return value
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"{'-' if n < 0 else ''}₹{s}"


@register.filter
def fdate(d, flags=""):
    """House date style: 1st February. Flags: w = weekday (Monday, 1st February), y = year, t = plain text (no <sup>)."""
    return dates.nice(d, weekday="w" in flags, year="y" in flags, html="t" not in flags)


@register.filter
def frange(a, b):
    """1st–7th February, or 28th February–2nd March."""
    return dates.span(a, b, html=True)


@register.filter
def fweeks(weeks, flags=""):
    """Every week's dates in one line: 1st–7th & 5th–11th February 2027. Flags: y = year."""
    return dates.spans([(w["start"], w["end"]) for w in weeks or []], year="y" in flags, html=True)


@register.filter
def pct(part, whole):
    try:
        return max(0, min(100, round(100 * float(part) / float(whole))))
    except (TypeError, ValueError, ZeroDivisionError):
        return 0


@register.filter
def initials(user):
    name = getattr(user, "full_name", "") or getattr(user, "email", "?")
    parts = [p for p in re.split(r"[\s@.]+", name) if p]
    return "".join(p[0] for p in parts[:2]).upper() or "?"


ICONS = {
    "check": '<path d="M5 12.5 10 17 19 7"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "level": '<path d="M4 20 10 9l4 6 2-3 4 8Z"/>',
    "cal": '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
    "users": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5.5 6.5-5.5s5.5 2 6.5 5.5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7M18 14.5c2 .7 3.2 2.6 3.7 5.5"/>',
    "pin": '<path d="M12 21s-7-6.2-7-11.5a7 7 0 0 1 14 0C19 14.8 12 21 12 21Z"/><circle cx="12" cy="9.5" r="2.5"/>',
    "mountain": '<path d="M2 20 9 7l4 6 3-4 6 11Z"/><path d="m7.5 10 1.5 1.5L10.5 10"/>',
    "shield": '<path d="M12 3 4.5 6v6c0 4.5 3.2 7.8 7.5 9 4.3-1.2 7.5-4.5 7.5-9V6Z"/><path d="m8.5 12 2.5 2.5 4.5-5"/>',
    "guide": '<circle cx="12" cy="6" r="2.5"/><path d="M9 21v-6l-2-1 2-5h6l2 5-2 1v6M12 15v6"/>',
    "medical": '<rect x="3.5" y="5.5" width="17" height="14" rx="3"/><path d="M12 9v7M8.5 12.5h7M9 5.5V4h6v1.5"/>',
    "car": '<path d="M5 16V11l2-5h10l2 5v5"/><path d="M3 16h18v3H3zM7 19v1.5M17 19v1.5M5 11h14"/><circle cx="8" cy="13.5" r=".8"/><circle cx="16" cy="13.5" r=".8"/>',
    "cloud": '<path d="M7 18a4.5 4.5 0 0 1-.6-9A6 6 0 0 1 18 8.5a4.8 4.8 0 0 1-.5 9.5Z"/><path d="M9 21l1-2M13 21l1-2"/>',
    "refund": '<path d="M4 12a8 8 0 1 0 2.5-5.8"/><path d="M4 4v4h4"/><path d="M12 8v8M9.5 10.2c0-1 1.1-1.7 2.5-1.7s2.5.7 2.5 1.8-1.2 1.4-2.5 1.7-2.5.7-2.5 1.8 1.1 1.7 2.5 1.7 2.5-.7 2.5-1.7"/>',
    "lock": '<rect x="5" y="10.5" width="14" height="10" rx="2.5"/><path d="M8 10.5V8a4 4 0 0 1 8 0v2.5"/>',
    "group": '<circle cx="12" cy="7.5" r="3"/><circle cx="5.5" cy="10" r="2.2"/><circle cx="18.5" cy="10" r="2.2"/><path d="M6.5 20c.7-3.4 2.8-5.5 5.5-5.5s4.8 2.1 5.5 5.5M2 18.5c.4-2 1.6-3.3 3.3-3.6M22 18.5c-.4-2-1.6-3.3-3.3-3.6"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4Z"/><path d="M8 9.5h8M8 12.5h5"/>',
    "snow": '<path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7"/><path d="m9.5 3.5 2.5 2 2.5-2M9.5 20.5l2.5-2 2.5 2M4 10.6l3.2.3-1.2-3M20 13.4l-3.2-.3 1.2 3M4 13.4l3.2-.3-1.2 3M20 10.6l-3.2.3 1.2-3"/>',
    "plane": '<path d="M10.5 13.5 3 11l1.5-1.5 8 .5 4-4.5c1-1 2.6-1.3 3.2-.7s.3 2.2-.7 3.2l-4.5 4 .5 8L13.5 21 11 13.5"/>',
    "bed": '<path d="M3 18V7M3 13h18v5M21 18v-3a3 3 0 0 0-3-3h-8v1"/><circle cx="6.5" cy="10.5" r="1.8"/>',
    "food": '<path d="M5 3v8a2.5 2.5 0 0 0 5 0V3M7.5 11v10M16.5 21V3c-2 1-3 4-3 7s1 3 3 3"/>',
    "fire": '<path d="M12 3c.6 3.2 4.8 5.3 4.8 10.2a4.8 4.8 0 0 1-9.6 0c0-2.4 1.2-4 2.5-5.2.2 1.6.9 2.7 2.1 3.2-.2-3.1.2-5.6.2-8.2z"/><path d="M6 21h12"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "spa": '<path d="M12 20c-4 0-7-2.5-7-6 2.5 0 5 1 7 3 2-2 4.5-3 7-3 0 3.5-3 6-7 6Z"/><path d="M12 17c-1.6-2-2.5-4-2.5-6.5S11 5 12 4c1 1 2.5 4 2.5 6.5S13.6 15 12 17Z"/>',
    "ticket": '<path d="M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3Z" transform="translate(0 2)"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7 8 6 8-6"/>',
    "phone": '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    "logout": '<path d="M15 4h3a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-3M10 16l-4-4 4-4M6 12h10"/>',
    "home": '<path d="M3 11 12 4l9 7v9H3z"/><path d="M9 20v-6h6v6"/>',
    "doc": '<path d="M6 3h8l4 4v14H6Z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
    "sparkle": '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8Z"/><path d="M19 17l.7 1.8 1.8.7-1.8.7L19 22l-.7-1.8-1.8-.7 1.8-.7Z"/>',
    "skate": '<path d="M5 4h5l1 7h5a3 3 0 0 1 3 3v1H5Z"/><path d="M3 19h18M7 15v4M16 15v4"/>',
    "send": '<path d="M4 12 20 4l-6 16-3-7Z"/><path d="m11 13 9-9"/>',
    # payment page (29 Nov 2026)
    "scan": '<path d="M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16"/><rect x="8" y="8" width="3" height="3"/><rect x="13" y="8" width="3" height="3"/><rect x="8" y="13" width="3" height="3"/><path d="M13 13h3v3M13 16h.01"/>',
    "insta": '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17" cy="7" r=".9"/>',
    "wallet": '<path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H17v3"/><path d="M4 7.5v10A2.5 2.5 0 0 0 6.5 20H20V8H6.5A2.5 2.5 0 0 1 4 7.5Z"/><path d="M16 14h.01"/><circle cx="16" cy="14" r="1.2"/>',
    "bank": '<path d="M3 9.5 12 4l9 5.5M4.5 9.5h15M3.5 20h17M6 9.5V17M10 9.5V17M14 9.5V17M18 9.5V17M4.5 17h15"/>',
    "upload": '<path d="M12 16V4M7 9l5-5 5 5"/><path d="M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15"/>',
    "copy": '<rect x="8.5" y="8.5" width="11" height="11" rx="2.5"/><path d="M15.5 8.5V6A1.5 1.5 0 0 0 14 4.5H6A1.5 1.5 0 0 0 4.5 6v8A1.5 1.5 0 0 0 6 15.5h2.5"/>',
    "image": '<rect x="3.5" y="4.5" width="17" height="15" rx="3"/><circle cx="9" cy="10" r="1.8"/><path d="m4 17 5-4.5 4 3.5 3-2.5 4 3.5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.5h.01"/>',
}


@register.simple_tag
def icon(name, cls="ico"):
    path = ICONS.get(name, ICONS["sparkle"])
    return mark_safe(f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true">{path}</svg>')


CAT_ICON = {"adventure": "mountain", "wellness": "spa", "culture": "food", "music": "music", "stay": "bed"}


@register.filter
def cat_icon(cat):
    return CAT_ICON.get(cat, "sparkle")


# The client's photos of 1 Dec 2026 come in several shapes. Where a slot is tall on desktop but wide on phones
# (home highlight cards, itinerary day photos), the phone gets the wide version of the same scene through <picture>.
# Desktop photo -> phone photo (3 Dec 2026: the client's ATV and bonfire photos come in wide versions too).
PHONE_PHOTOS = {
    "img/photos/c-atv-tall.webp": "img/photos/c-atv-wide.webp",
    "img/photos/c-snowyoga-tall.webp": "img/photos/c-snowyoga-wide.webp",
    "img/photos/c-sufi-tall.webp": "img/photos/c-sufi-wide.webp",
    "img/photos/c-apres-tall.webp": "img/photos/c-bonfire-wide.webp",
    "img/photos/c-apres-party-tall.webp": "img/photos/c-apres-wide.webp",
    "img/photos/c-skiing-sq.webp": "img/photos/c-skiing-wide.webp",
    "img/photos/c-snowyoga-sq.webp": "img/photos/c-snowyoga-wide.webp",
    "img/photos/c-apres-sq.webp": "img/photos/c-apres-wide-2.webp",
}


@register.filter
def phone_photo(path):
    """The wide phone version of a photo, or "" when the photo has none."""
    return PHONE_PHOTOS.get(path, "")
