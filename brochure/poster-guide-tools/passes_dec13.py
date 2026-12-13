"""The three festival passes and the client's new chapter order (13 Dec 2026), in the poster guide, edited in place.

The Festival Pass (₹63,500, accommodation not included) is replaced by the Silver (₹65,000), Gold (₹95,000) and
Platinum (₹1,05,000) passes, each with accommodation included. The original source PDF is gone, so this edits the
last guide (Downloads/pdf12.pdf) the same way update_guide.py did: old text and shapes out with redactions, photos
dropped from the content streams, new text, cards and photos typeset by Chromium and stamped on top.

The guide's chapters, in the client's order: Festival Pass, Accommodation, Seven Days, After Dark, Other
Experiences, Book Now. Source pages are reordered at the end (source page 6 becomes page 3) and a seventh page,
Book Now, is added: an independent copy of page 6's background, header and footer, cleared and set afresh.

  p1  the contents row: the six chapters in the new order; Next up -> Festival Pass
  p2  "FESTIVAL PASS": the client's lead, and the three pass cards (Silver, Gold, Platinum) with every inclusion;
      the eight tiles, the photo and the pass badges go
  p3  Seven Days: Week 1 date beside each day's title; the client's justified "Please note"
  p5  Snow Yoga and Sound Meditation are in the Platinum Pass; Next up -> Book Now
  p6  "ACCOMMODATION": the Grand Mumtaz rooms large (Premium Room; Premium Executive Room with a WhatsApp upgrade
      button), the Silver Pass's 3-star property smaller and uncropped; How to Book and the buttons move to p7
  p7  "BOOK NOW": the three booking steps, a photo, and the Book Now and Terms buttons

usage: python passes_dec13.py SRC.pdf FONTDIR OUT.pdf WORKDIR   (all absolute paths)"""
import json
import pathlib
import re
import sys
import urllib.parse

import pymupdf
from PIL import Image

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from guidelib import WEB, Lib  # noqa: E402
import photos  # noqa: E402

WEB["nw450"] = ("SoulskiSerifDisplay-400i.ttf", 450)

SRC, FONTDIR, OUT, WORK = sys.argv[1], sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
WORK.mkdir(exist_ok=True)
L = Lib(FONTDIR)
L.calibrate(WORK)

ROOT = pathlib.Path(__file__).resolve().parents[2]
IMG = ROOT / "static" / "img"
IMG3 = ROOT / "brochure" / "assets" / "img" / "stay" / "three-star"
DATA = json.loads((ROOT / "data" / "soulski.json").read_text(encoding="utf-8"))
SITE = "https://socialskiclub.com"

NB = " "
INK, INK2, CREAM, MINT, MINT2, GOLD, GREY = "#14221c", "#12261f", "#f2f3ee", "#b9d3c6", "#dce9e2", "#d99a3a", "#5f7369"
TILE = "#e4e9e1"   # the guide's light tile colour
LS = {"b800": -0.0155, "b800L": -0.02, "b900": -0.02, "mono": 0.14, "monoE": 0.158}

PAGES = range(1, 8)                         # 7 is the new Book Now page
remove = {p: [] for p in PAGES}             # text bands (x0, x1, y_top, y_bottom)
remove_art = {p: [] for p in PAGES}         # vector shapes fully inside these rects go
html = {p: [] for p in PAGES}
expect_gone = {p: [] for p in PAGES}
LINKS = {p: [] for p in PAGES}              # (rect, uri), added after the overlay is stamped
photo_jobs = []                             # torn-edge photos, made once the PDF is open (they borrow its edges)


def rm(p, x0, x1, base, size, top=0.45, bottom=0.12):
    remove[p].append((x0 - 0.6, x1 + 0.6, base - top * size, base - bottom * size))
    expect_gone[p].append((round(base, 1), round(x0, 1)))


def text(p, x, base, s, font, size, color, ls=0.0, width=None, lh=None, align="left", xr=None,
         bfont=None, bcolor=None, max_lines=None, justify=False):
    lines = L.wrap(L.runs(s, font, color, bfont, bcolor), size, ls, width)
    if max_lines and len(lines) > max_lines:
        raise SystemExit(f"p{p}: {s[:50]!r} needs {len(lines)} lines, room for {max_lines}")
    for i, ln in enumerate(lines):
        # justified: the last line stays ragged, and so does a line of one or two words (stretched, it opens a hole)
        words = len("".join(r[0] for r in ln).split())
        a = "justify" if justify and i < len(lines) - 1 and words > 2 else align
        html[p].append(L.line_html(ln, x, base + i * (lh or 0), size, ls, a, xr, width))
    return base + (len(lines) - 1) * (lh or 0), len(lines)


def tw(s, font, size, ls=0.0):
    """Ink width of one line (no trailing letter-spacing)."""
    return L.width(s, font, size, ls) - ls * size


def ctext(p, cx, base, s, font, size, color, ls=0.0):
    text(p, cx - tw(s, font, size, ls) / 2, base, s, font, size, color, ls, max_lines=1)


def box(p, x, y, w, h, css):
    html[p].append(f'<div style="position:absolute;left:{x:.3f}pt;top:{y:.3f}pt;width:{w:.3f}pt;height:{h:.3f}pt;{css}"></div>')


def hline(p, x0, x1, y, color, h=0.6):
    box(p, x0, y, x1 - x0, h, f"background:{color}")


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


def inr(n):
    s = str(int(n))
    if len(s) > 3:
        s = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", s[:-3]) + "," + s[-3:]
    return "₹" + s


DOTS = []   # (page, x, base, size): titles that end in a gold dot


def title_line(p, x, base, s, size, ls, dot=False):
    """A big page title. Its gold dot is drawn once the title is on the page, after the ink of its last letter, as
    on the guide's own titles: 0.053 x size clear of the letter, 0.2 x size across, its top 0.341 x size above the
    baseline (measured on pages 2 and 3 of pdf12)."""
    text(p, x, base, s, "b900", size, INK, round(ls, 4), max_lines=1)
    if dot:
        DOTS.append((p, x, base, size))


def ink_right(page, x0, y0, y1):
    """The right edge of the dark ink in a band of the page, in pt."""
    import numpy as np
    z = 8
    pix = page.get_pixmap(clip=pymupdf.Rect(x0, y0, 567.0, y1), matrix=pymupdf.Matrix(z, z))
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.h, pix.w, pix.n)[:, :, :3].mean(axis=2)
    return x0 + np.nonzero((a < 90).any(axis=0))[0].max() / z


def nextup(p, label, old_text, old_arrow):
    """Footer "NEXT UP ▶ LABEL", flush right as on every page (the old one's text and arrow go)."""
    for x0, x1 in old_text:
        rm(p, x0, x1, 830.25, 6.05)
    remove_art[p].append(old_arrow)
    ax = 567.0 - len(label) * 6.05 * (0.6 + 0.16) - 6.5 - 6.0     # the arrow's left edge, as update_guide.py sets it
    text(p, 0, 830.25, label, "mono", 6.05, GOLD, 0.16, align="right", xr=567.0)
    html[p].append(f'<svg style="position:absolute;left:{ax:.3f}pt;top:824.72pt;width:6pt;height:6pt" viewBox="0 0 6 6">'
                   f'<path d="M0 0L6 3L0 6Z" fill="{GOLD}"/></svg>')
    text(p, 0, 830.25, "NEXT UP", "mono", 6.05, GOLD, 0.16, align="right", xr=ax - 6.5)


# the website's own icons (core/templatetags/soulski.py)
SITE_ICONS = {
    "ticket": '<path d="M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3Z" transform="translate(0 2)"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
    "cal": '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "spa": '<path d="M12 20c-4 0-7-2.5-7-6 2.5 0 5 1 7 3 2-2 4.5-3 7-3 0 3.5-3 6-7 6Z"/><path d="M12 17c-1.6-2-2.5-4-2.5-6.5S11 5 12 4c1 1 2.5 4 2.5 6.5S13.6 15 12 17Z"/>',
    "bed": '<path d="M3 18V7M3 13h18v5M21 18v-3a3 3 0 0 0-3-3h-8v1"/><circle cx="6.5" cy="10.5" r="1.8"/>',
    "arrow": '<path d="M5 12h14M13 6l6 6-6 6"/>',
    "mail": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="m4 7 8 6 8-6"/>',
    "wallet": '<path d="M4 7.5A2.5 2.5 0 0 1 6.5 5H17v3"/><path d="M4 7.5v10A2.5 2.5 0 0 0 6.5 20H20V8H6.5A2.5 2.5 0 0 1 4 7.5Z"/><path d="M16 14h.01"/><circle cx="16" cy="14" r="1.2"/>',
    "chat": '<path d="M4 5h16v11H9l-5 4Z"/><path d="M8 9.5h8M8 12.5h5"/>',
}


def badge_icon(p, x, y, size, name, icon_ratio=0.5):
    """A pine circle with a gold site icon, as on the cover's contents row."""
    ic = size * icon_ratio
    html[p].append(
        f'<svg style="position:absolute;left:{x:.3f}pt;top:{y:.3f}pt;width:{size}pt;height:{size}pt" viewBox="0 0 {size} {size}">'
        f'<circle cx="{size / 2}" cy="{size / 2}" r="{size / 2}" fill="{INK2}"/>'
        f'<g transform="translate({(size - ic) / 2} {(size - ic) / 2}) scale({ic / 24})" fill="none" stroke="{GOLD}" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{SITE_ICONS[name]}</g></svg>')


def check(p, x, base, color, size):
    top = base - 0.78 * size
    html[p].append(f'<svg style="position:absolute;left:{x:.3f}pt;top:{top:.3f}pt;width:{size}pt;height:{size}pt" viewBox="0 0 24 24" '
                   f'fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">'
                   f'<path d="M5 12.5l4.5 4.5L19 7.5"/></svg>')


def button(p, x, cy, h, label, size, pad, uri, seed, ls=0.02, right=False):
    """A gold torn-paper button, dead straight (rounds 8 to 10), with Barlow Black capitals; clickable."""
    w = tw(label, "b900", size, ls) + 2 * pad
    if right:
        x -= w
    png = WORK / f"btn-p{p}-{seed}.png"
    bw, bh, ox, oy = photos.torn_paper(w, h, hexrgb(GOLD), png, seed=seed, straight=True)
    html[p].append(f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{x - ox:.3f}pt;'
                   f'top:{cy - h / 2 - oy:.3f}pt;width:{bw:.3f}pt;height:{bh:.3f}pt">')
    text(p, x + pad, cy + 0.354 * size, label, "b900", size, INK2, ls, max_lines=1)
    LINKS[p].append((pymupdf.Rect(x, cy - h / 2, x + w, cy + h / 2), uri))
    return x, w


# photo labels: a small pine tag with gold capitals on the photo's lower-left corner, turned with the photo
TAG_SIZE, TAG_LS, TAG_PAD, TAG_H = 5.6, 0.16, 5.0, 12.0


def photo_tag(p, x, y, w, h, deg, label, dx=7.0, dy=7.0):
    import math
    r = math.radians(deg)
    cx, cy, vx, vy = x + w / 2, y + h / 2, -w / 2, h / 2
    px, py = cx + vx * math.cos(r) - vy * math.sin(r), cy + vx * math.sin(r) + vy * math.cos(r)
    tlw = tw(label, "mono6", TAG_SIZE, TAG_LS)
    top = -dy - TAG_H
    tb = top + TAG_H / 2 + 0.36 * TAG_SIZE - L.k["mono6"] * TAG_SIZE
    html[p].append(
        f'<div style="position:absolute;left:{px:.3f}pt;top:{py:.3f}pt;transform-origin:0 0;transform:rotate({deg:.3f}deg)">'
        f'<div style="position:absolute;left:{dx}pt;top:{top:.3f}pt;width:{tlw + 2 * TAG_PAD:.3f}pt;height:{TAG_H}pt;'
        f'background:{INK2};opacity:0.92"></div>'
        f'<div class="l" style="left:{dx + TAG_PAD}pt;top:{tb:.3f}pt;font-size:{TAG_SIZE}pt;letter-spacing:{TAG_LS}em">'
        f'<span style="font-family:mono6;color:{GOLD}">{label}</span></div></div>')


def photo(p, x, y, w, h, template, src, deg=0.0, tag=None, **crop):
    """A torn-edge photo with a drop shadow, its visible part x, y, w, h, leaning deg; made when the PDF is open."""
    photo_jobs.append((p, x, y, w, h, template, pathlib.Path(src), crop, deg, tag))


X0, X1, GAP = 28.5, 567.0, 9.0
CW = (X1 - X0 - 2 * GAP) / 3
NOTCH = 9.75
PAD = 11.25

# ================= PAGE 1 · cover: the contents row in the client's order =================
for _x0, _x1, _b in ((77.47, 86.85, 740.25), (56.48, 107.81, 755.25), (185.21, 194.59, 740.25), (174.55, 203.8, 755.25),
                     (292.96, 302.33, 740.25), (270.54, 324.48, 755.25), (400.7, 410.08, 740.25), (391.08, 419.67, 755.25),
                     (376.07, 434.67, 768.75), (508.43, 517.81, 740.25), (475.68, 549.3, 755.25), (496.8, 529.4, 768.75)):
    rm(1, _x0, _x1, _b, 12.49 if _b > 750 else 7.0)
remove_art[1].append(pymupdf.Rect(27.0, 692.0, 568.0, 731.0))          # the five icon badges
NAV = [("ticket", "FESTIVAL PASS", ""), ("bed", "ACCOMMODATION", ""), ("cal", "SEVEN DAYS", ""),
       ("music", "AFTER DARK", ""), ("spa", "OTHER", "EXPERIENCES"), ("arrow", "BOOK NOW", "")]
COLW = (567.0 - 28.3) / len(NAV)
for _i, (_ic, _l1, _l2) in enumerate(NAV):
    _cx = 28.3 + COLW * (_i + 0.5)
    badge_icon(1, _cx - 15.0, 697.0, 30.0, _ic)
    ctext(1, _cx, 740.25, f"{_i + 1:02d}", "mono", 7.0, GOLD, LS["mono"])
    for _l, _b in ((_l1, 755.25), (_l2, 768.75)):
        if _l:
            assert tw(_l, "b800", 12.49, LS["b800L"]) < COLW - 8.0, _l
            ctext(1, _cx, _b, _l, "b800", 12.49, INK2, LS["b800L"])
nextup(1, "FESTIVAL PASS", ((465.28, 496.44), (516.45, 565.96)), pymupdf.Rect(503.6, 824.3, 510.4, 831.2))

# ================= PAGE 2 · Festival Pass =================
# the title's first line "IN THE" becomes "FESTIVAL" (the second line, PASS and its dot, stays)
rm(2, 28.34, 170.02, 89.25, 63.77, top=0.7, bottom=0.35)   # upper part only: the glyph boxes of PASS reach up into this line
LS_T = (170.02 - 28.34 - L.width("IN THE", "b900", 63.77, 0)) / (63.77 * 5)   # the big titles' own letter-spacing
title_line(2, 28.34, 89.25, "FESTIVAL", 63.77, LS_T)
# the client's lead, line for line, in the size and leading of the guide's leads
rm(2, 28.3, 293.5, 161.2, 11.5); rm(2, 28.3, 274.8, 175.5, 11.5)
LEAD2 = ("Choose your festival pass to suit your preferred experience and level of indulgence.\n"
         "Three thoughtfully curated passes – Silver, Gold & Platinum.\nExperience SOULSKI, your way.")
text(2, 28.3, 161.2, LEAD2, "nw450", 11.5, INK, 0, None, 14.3, max_lines=3)
for _ln in LEAD2.split("\n"):
    assert 28.3 + L.width(_ln, "nw450", 11.5, 0) < 567.0, _ln

# the eight tiles and the photo go (client, 13 Dec 2026): the page shows the pass cards only
remove[2].append((28.0, 340.0, 194.0, 524.0))
for _x0, _x1, _b, _s in ((38.5, 138.37, 220.5, 11.4), (194.87, 268.32, 221.25, 11.4), (38.5, 85.52, 472.5, 11.4),
                         (194.89, 319.0, 483.75, 7.24)):
    expect_gone[2].append((round(_b, 1), round(_x0, 1)))
remove_art[2].append(pymupdf.Rect(28.0, 190.0, 340.0, 524.0))          # the tiles
rm(2, 352.25, 440.83, 473.81, 5.59)                                     # the photo's tag
remove_art[2].append(pymupdf.Rect(345.0, 464.0, 448.0, 484.0))
STRIP = {2: ["Im1"], 7: ["Im1", "fzFrm0"]}  # (fzImg0 is in the resources but never drawn)                              # images / overlays dropped from page streams
# the old ₹63,500 bar and its transfers note
remove[2].append((28.0, 567.5, 528.0, 662.0))
remove_art[2].append(pymupdf.Rect(28.0, 532.0, 567.5, 600.0))
remove_art[2].append(pymupdf.Rect(28.0, 612.0, 31.0, 661.0))

# the three passes, from the website's data: Silver at the left, Gold in the middle, Platinum at the right; every
# inclusion, nothing that is not in the pass, no badges. Each card in its metal: the website's own gradients
# (static/css/site.css, --metal-*). Platinum and Silver clearly apart (client, 13 Dec 2026): Platinum the deeper cool
# grey metal, Silver the bright near-white one
METAL = {
    "platinum": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,255,255,.42) 44%,rgba(255,255,255,0) 60%),"
                        "linear-gradient(160deg,#DADDE1 0%,#B0B5BB 30%,#8F959C 62%,#C3C7CC 100%)",
                     t=INK, t2="rgba(20,34,28,.82)", rl="rgba(20,34,28,.24)", edge="#7f858c"),
    "gold": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,248,222,.55) 44%,rgba(255,255,255,0) 60%),"
                    "linear-gradient(160deg,#F8E8B2 0%,#E4C36F 30%,#CDA246 62%,#F0D992 100%)",
                 t="#2A1F08", t2="rgba(42,31,8,.74)", rl="rgba(42,31,8,.22)", edge="#b98f3c"),
    "silver": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,255,255,.8) 44%,rgba(255,255,255,0) 60%),"
                      "linear-gradient(160deg,#FFFFFF 0%,#F3F4F5 30%,#E0E2E5 62%,#F9F9FA 100%)",
                   t=INK, t2="rgba(20,34,28,.68)", rl="rgba(20,34,28,.14)", edge="#c4c8cd"),
}
STARS = {"platinum": "4-STAR PROPERTY", "gold": "4-STAR PROPERTY", "silver": "3-STAR PROPERTY"}
PKG = {p["slug"]: p for p in DATA["packages"]}


def card(p, x, y, h, m):
    """A pass card in its metal: the guide's notched card shape, the website's gradient."""
    clip = f"clip-path:polygon(0 0,calc(100% - {NOTCH}pt) 0,100% {NOTCH}pt,100% 100%,0 100%)"
    box(p, x, y, CW, h, f"background:{m['edge']};{clip}")                      # a hairline edge in a darker metal
    html[p].append(f'<div style="position:absolute;left:{x + 0.6:.3f}pt;top:{y + 0.6:.3f}pt;width:{CW - 1.2:.3f}pt;'
                   f'height:{h - 1.2:.3f}pt;background:{m["bg"]};clip-path:polygon(0 0,calc(100% - {NOTCH - 0.25}pt) 0,'
                   f'100% {NOTCH - 0.25}pt,100% 100%,0 100%)"></div>')


TOP2, BOT2 = 207.0, 801.0
IT_SIZE, IT_LH, IT_GAP = 8.4, 11.6, 9.6
for i, slug in enumerate(("silver", "gold", "platinum")):
    pk, m = PKG[slug], METAL[slug]
    assert pk["is_active"], slug
    x = X0 + i * (CW + GAP)
    lx, rx, w = x + PAD, x + CW - PAD, CW - 2 * PAD
    card(2, x, TOP2, BOT2 - TOP2, m)
    text(2, lx, TOP2 + 21.0, STARS[slug], "mono", 6.0, m["t2"], 0.14)
    text(2, lx, TOP2 + 52.0, pk["name"].upper(), "b900", 24.0, m["t"], LS["b900"], max_lines=1)
    price = inr(pk["price_per_person"])
    text(2, lx, TOP2 + 89.0, f"**₹**{price[1:]}", "b900", 32.0, m["t"], -0.01, bfont="s700", max_lines=1)
    _pw = L.width(price[1:], "b900", 32.0, -0.01) + L.width("₹", "s700", 32.0, -0.01)
    # "PER / PERSON" stacked beside the price (on one line it runs past the Platinum card's edge)
    text(2, lx + _pw + 5.0, TOP2 + 81.0, "PER", "mono", 6.0, m["t2"], 0.14)
    text(2, lx + _pw + 5.0, TOP2 + 89.0, "PERSON", "mono", 6.0, m["t2"], 0.14)
    assert lx + _pw + 5.0 + tw("PERSON", "mono", 6.0, 0.14) < rx, slug
    _b, _ = text(2, lx, TOP2 + 108.0,
                 f"Reserve with **{inr(pk['deposit_per_person'])}** per person. Pay the balance 30 days before the festival.",
                 "s400", 7.6, m["t2"], 0, w, 10.2, bfont="s700", bcolor=m["t"], max_lines=2, justify=True)
    hline(2, lx, rx, _b + 9.0, m["rl"])
    y = _b + 28.0
    text(2, lx, y, "IN THIS PASS", "mono", 6.0, m["t2"], 0.14)
    y += 17.0
    for item in [ln.strip() for ln in pk["includes"].splitlines() if ln.strip()]:
        check(2, lx, y, m["t"], 7.2)
        y, _ = text(2, lx + 11.5, y, item, "s400", IT_SIZE, m["t"], 0, w - 11.5, IT_LH, max_lines=3, justify=True)
        y += IT_LH + IT_GAP
    if pk.get("note"):
        hline(2, lx, rx, y - 6.0, m["rl"])
        y, _ = text(2, lx, y + 8.0, pk["note"], "s400", 7.6, m["t"], 0, w, 10.2, max_lines=3, justify=True)
        y += IT_LH + IT_GAP
    last = y - IT_LH - IT_GAP
    assert last + 12.0 < BOT2, (slug, last)
    print(f"p2 {slug}: last baseline {last:.1f} (card ends {BOT2})")
nextup(2, "ACCOMMODATION", ((469.86, 501.02), (521.03, 565.96)), pymupdf.Rect(502.0, 824.3, 520.6, 831.2))

# ================= PAGE 3 · Seven days: the client's note =================
NOTE3_TOP, NOTE3_X = 736.0, 344.0
text(3, NOTE3_X + 10.0, 744.8, "PLEASE NOTE", "mono", 6.4, GOLD, LS["monoE"])
_n3, _nl3 = text(3, NOTE3_X + 10.0, 758.2,
                 "**Each festival pass has a different set of inclusions.** We request all guests to carefully review the "
                 "inclusions of their preferred pass before making a booking. Experiences, services and amenities may vary "
                 "depending on the pass selected.", "s400", 7.55, INK, 0, X1 - NOTE3_X - 10.0, 10.1, bfont="s700", bcolor=INK2,
                 max_lines=5, justify=True)
assert _n3 + 3.0 < 812.0, _n3
box(3, NOTE3_X, NOTE3_TOP, 2.0, _n3 + 3.5 - NOTE3_TOP, f"background:{GOLD}")
print(f"p3 note: {_nl3} lines, last baseline {_n3:.1f}")

# ================= PAGE 5 · Wellness: in the Platinum Pass; Book Now is the last chapter =================
rm(5, 238.1, 288.2, 252.0, 7.99)
text(5, 238.1, 252.0, "Platinum Pass.", "s400", 7.99, INK)
nextup(5, "BOOK NOW", ((396.28, 427.48), (447.53, 566.03)), pymupdf.Rect(434.5, 824.3, 441.4, 831.2))

# ================= PAGE 6 · Accommodation =================
# the title is just "ACCOMMODATION", on one line, with its dot
rm(6, 28.29, 413.82, 79.5, 53.29, top=0.7, bottom=0.35)                # THE ACCOMMODATION (upper part: the lines overlap)
rm(6, 28.29, 208.61, 123.75, 53.29, top=0.45, bottom=-0.04)            # AND COST (lower part)
remove_art[6].append(pymupdf.Rect(209.8, 105.3, 221.3, 116.7))         # its dot
LS_6 = (413.82 - 28.29 - L.width("THE ACCOMMODATION", "b900", 53.29, 0)) / (53.29 * 16)
title_line(6, 28.29, 79.5, "ACCOMMODATION", 53.29, LS_6, dot=True)
# the old room photos (dropped from the stream, see ROOM_XREFS), their labels, the rooms bar, the old cost cards,
# How to Book, its rule and the two buttons (they move to the Book Now page)
ROOM_XREFS = {891, 893, 895, 897, 899, 901, 887, 889}                  # six room photos, two buttons
rm(6, 28.5, 85.69, 303.75, 6.4); rm(6, 306.75, 412.43, 303.75, 6.4)
remove[6].append((28.0, 567.5, 428.0, 479.0)); remove_art[6].append(pymupdf.Rect(28.0, 427.5, 567.5, 478.7))
remove[6].append((28.0, 567.5, 489.0, 677.0)); remove_art[6].append(pymupdf.Rect(28.0, 489.0, 567.5, 677.0))
remove[6].append((28.0, 567.5, 685.0, 741.0))
for _x0, _b in ((28.29, 697.5), (88.39, 706.5), (250.9, 717.75), (413.5, 736.5)):
    expect_gone[6].append((round(_b, 1), round(_x0, 1)))
remove_art[6].append(pymupdf.Rect(28.0, 751.5, 567.5, 753.6))
rm(6, 41.5, 175.32, 781.5, 12.0); rm(6, 336.38, 553.98, 781.5, 12.0)
nextup(6, "SEVEN DAYS", ((364.32, 395.49), (415.49, 565.97)), pymupdf.Rect(403.0, 824.3, 410.0, 831.2))

# the room names highlighted (client, 13 Dec 2026): gold capitals on a black label, as the guide's photo tags
PILL_SIZE, PILL_H, PILL_PAD = 6.4, 14.0, 7.0


def label_pill(p, x, base, label):
    """A black label with gold mono capitals, its text on baseline `base`; returns the label's right edge."""
    w = tw(label, "mono6", PILL_SIZE, LS["monoE"]) + 2 * PILL_PAD
    box(p, x, base - 0.36 * PILL_SIZE - PILL_H / 2, w, PILL_H, f"background:{INK2}")
    text(p, x + PILL_PAD, base, label, "mono6", PILL_SIZE, GOLD, LS["monoE"], max_lines=1)
    return x + w


# the Grand Mumtaz rooms, large: three photos a row, each row under its label (client, 13 Dec 2026)
ROOM_H = 134.0
ROOM = IMG / "stay" / "rooms"
ROOM_ROWS = [
    ("PREMIUM ROOM", 315.0, 326.0, [("premium-0-bedroom.webp", dict(fx=0.55), -0.8), ("premium-2-wardrobe.webp", dict(fx=0.45), 0.9),
                                    ("premium-1-bathroom.webp", dict(fy=0.55), -0.6)]),
    ("PREMIUM EXECUTIVE ROOM", 486.0, 518.0, [("executive-1-bedroom.webp", dict(fx=0.5), 0.7), ("executive-2-bedroom.webp", dict(fx=0.5), -0.9),
                                              ("executive-4-bathtub.webp", dict(fy=0.55), 0.8)]),
]
for _label, _lb, _top, _shots in ROOM_ROWS:
    label_pill(6, X0, _lb, _label)
    for _k, (_f, _kw, _deg) in enumerate(_shots):
        photo(6, X0 + _k * (CW + GAP), _top, CW, ROOM_H, 891, ROOM / _f, _deg, **_kw)
# under the Premium Executive Room label: a WhatsApp link to ask for the upgrade, the message already written. Plain
# black capitals with an underline and an arrow (client, 13 Dec 2026: not a gold button), still clickable
_wa = re.sub(r"\D", "", DATA["festival"]["whatsapp"])
WA_MSG = ("Hello Social Ski Club, I would like to upgrade my accommodation to the Premium Executive Room for SOULSKI 2027. "
          "Could you please share the availability and the additional cost?")
WA_URI = f"https://wa.me/{_wa}?text={urllib.parse.quote(WA_MSG)}"
UP_LABEL, UP_SIZE, UP_B = "UPGRADE TO THIS CATEGORY AT EXTRA COST  →", 9.6, 506.0
_bw = tw(UP_LABEL, "b900", UP_SIZE, 0.02)
text(6, X0, UP_B, UP_LABEL, "b900", UP_SIZE, INK2, 0.02, max_lines=1)
hline(6, X0, X0 + _bw, UP_B + 2.2, INK2, 0.8)
LINKS[6].append((pymupdf.Rect(X0 - 2.0, UP_B - 9.5, X0 + _bw + 2.0, UP_B + 5.0), WA_URI))
print(f"p6 upgrade link {_bw:.1f}pt wide -> {WA_URI[:60]}…")

# the Silver Pass's 3-star property: smaller, one row, every photo in its own full frame (no cropping)
SILVER = ["room-1-bed.jpg", "room-2-tv.jpg", "window-view.webp", "dining-hall.jpg"]   # window before dining (client)
_asp = [Image.open(IMG3 / f).size for f in SILVER]
_asp = [a / b for a, b in _asp]
H3 = (X1 - X0 - (len(SILVER) - 1) * GAP) / sum(_asp)
assert H3 < ROOM_H - 20.0 and 684.0 + H3 < 790.0, H3                                          # smaller than the Grand Mumtaz rooms
_pr = label_pill(6, X0, 674.0, "SILVER PASS · 3-STAR PROPERTY")
# the property's name beside its label (client, 13 Dec 2026)
text(6, _pr + 9.0, 674.0 - 0.36 * PILL_SIZE + 0.36 * 12.0, "HOTEL FLUORESCENCE", "b800", 12.0, INK2, LS["b800"], max_lines=1)
_x = X0
for _f, _a, _deg in zip(SILVER, _asp, (-0.6, 0.7, -0.5, 0.6)):
    photo(6, _x, 684.0, H3 * _a, H3, 893, IMG3 / _f, _deg)
    _x += H3 * _a + GAP
print(f"p6 3-star photos {H3:.1f}pt tall, rooms {ROOM_H}pt")

# ================= PAGE 7 · Book Now (new) =================
# a copy of page 6's background, header and footer (Next up: Book the week · socialskiclub.com); the rest is cleared
remove[7].append((0.0, 595.0, 30.0, 812.0))
remove_art[7].append(pymupdf.Rect(0.0, 29.0, 595.0, 812.5))
title_line(7, 28.34, 89.25, "BOOK", 63.77, LS_T)
title_line(7, 28.34, 141.75, "NOW", 63.77, LS_T, dot=True)
text(7, 28.3, 161.2, "Three simple steps, all online at socialskiclub.com/book.", "nw450", 11.5, INK, max_lines=1)

# the three steps of How to Book, as tiles in the guide's own notched shape, linked left to right
STEPS = [("cal", "BUILD YOUR WEEK", "Pick your pass, select the number of guests, and any activities you want."),
         ("mail", "SIGN IN WITH YOUR EMAIL", "We send a 6-digit code. No password to remember."),
         ("wallet", "PAY AND PACK", "Pay the booking amount now, by UPI or bank transfer. Remaining balance due 30 days "
                                    "before the festival.")]
ST_TOP, ST_H = 192.0, 180.0
for _i, (_ic, _t, _d) in enumerate(STEPS):
    _x = X0 + _i * (CW + GAP)
    box(7, _x, ST_TOP, CW, ST_H, f"background:{TILE};clip-path:polygon(0 0,calc(100% - {NOTCH}pt) 0,100% {NOTCH}pt,100% 100%,0 100%)")
    badge_icon(7, _x + 14.0, ST_TOP + 16.0, 32.0, _ic)
    text(7, 0, ST_TOP + 52.0, f"{_i + 1:02d}", "b900", 46.0, GOLD, LS["b900"], align="right", xr=_x + CW - 16.0)
    _tb, _ = text(7, _x + 14.0, ST_TOP + 86.0, _t, "b800", 15.0, INK2, LS["b800"], CW - 28.0, 15.5, max_lines=2)
    _db, _ = text(7, _x + 14.0, _tb + 19.0, _d, "s400", 8.8, INK, 0, CW - 28.0, 12.4, max_lines=5, justify=True)
    assert _db + 12.0 < ST_TOP + ST_H, (_t, _db)
    if _i < 2:   # a pine link with a gold arrow between this step and the next
        badge_icon(7, _x + CW + GAP / 2 - 9.0, ST_TOP + ST_H / 2 - 9.0, 18.0, "arrow", 0.62)
# three photos of the week in a row (client, 13 Dec 2026): the Kashmiri Sufi Night, First Tracks (from the Seven Days
# page) and the Kashmiri Wazwan Dinner; torn-edge like the guide's others (the Snow Yoga photo's edge), each tagged
PH7_TOP, PH7_H = 398.0, 304.0
PH7 = [("c-sufi-tall.webp", "KASHMIRI SUFI NIGHT", dict(fx=0.5), -0.7),
       ("day-first-tracks.jpg", "FIRST TRACKS", dict(fx=0.5, fy=0.4), 0.6),
       ("c-wazwan-sq.webp", "KASHMIRI WAZWAN DINNER", dict(fx=0.5), -0.5)]
for _k, (_f, _tag, _kw, _deg) in enumerate(PH7):
    photo(7, X0 + _k * (CW + GAP), PH7_TOP, CW, PH7_H, 622, IMG / "photos" / _f, _deg, tag=_tag, **_kw)
# the rule and the two buttons that were on the accommodation page (rounds 8 to 10)
hline(7, 28.5, 567.0, 752.2, INK, 0.8)
button(7, 28.5, 777.4, 28.0, "CLICK HERE TO BOOK NOW  →", 12.0, 13.0, SITE + "/book/", seed=11)
button(7, 567.0, 777.4, 28.0, "CLICK HERE TO READ OUR TERMS & CONDITIONS", 12.0, 13.0, SITE + "/#terms", seed=7, right=True)


# ================= apply =================
def lines_of(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t:
                out.append((round(ln["spans"][0]["origin"][1], 1), round(ln["bbox"][0], 1), t))
    return out


def strip_do(doc, stream_xrefs, names):
    """Drop '/Name Do' (an image or form drawn by the page) from these content streams."""
    left = set(names)
    for x in stream_xrefs:
        s = doc.xref_stream(x)
        for n in names:
            s2 = re.sub(rb"/" + n.encode() + rb"(?=\s)\s*Do\b", b"", s)
            if s2 != s:
                left.discard(n)
                s = s2
        doc.update_stream(x, s)
    assert not left, left


doc = pymupdf.open(SRC)
# page 7: an independent copy of page 6 (every object copied, so editing one never touches the other)
_src2 = pymupdf.open(SRC)
doc.insert_pdf(_src2, from_page=5, to_page=5)
assert len(doc) == 7
before = [lines_of(p) for p in doc]

# page 6: its room photos and old buttons are drawn by its overlay form; drop them there. Its old links go too.
_p6 = doc[5]
_refs = {}
for im in _p6.get_images(full=True):
    if im[0] in ROOM_XREFS:
        _refs.setdefault(im[9], []).append(im[7])
assert sum(len(v) for v in _refs.values()) == len(ROOM_XREFS), _refs
for _ref, _names in _refs.items():
    strip_do(doc, [_ref], _names)
for _l in _p6.get_links():
    _p6.delete_link(_l)
for _pno, _names in STRIP.items():
    strip_do(doc, doc[_pno - 1].get_contents(), _names)

# the new torn-edge photos, made from the guide's own photos' edges and shadows
for k, (p, x, y, w, h, tpl, src, kw, deg, tag) in enumerate(photo_jobs):
    png = WORK / f"p{p}-photo-{k}.png"
    bw, bh, ox, oy = photos.torn(doc, tpl, str(src), w, h, png, **kw)
    html[p].append(
        f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{x - ox:.3f}pt;top:{y - oy:.3f}pt;'
        f'width:{bw:.3f}pt;height:{bh:.3f}pt;transform-origin:{ox + w / 2:.3f}pt {oy + h / 2:.3f}pt;'
        f'transform:rotate({deg}deg)">')
    if tag:
        photo_tag(p, x, y, w, h, deg, tag)

# ---- page 3 (client, 13 Dec 2026): each day shows only its Week 1 date, set just right of the day's title. The two
# date lines under the title go, and each day's number, title and description are re-set centred in its band again
# (title and number 10pt lower, description 10.25pt higher), in the same fonts. Read from the page itself.
def p3_lines():
    out = []
    for b in doc[2].get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            sp = ln["spans"]
            t = "".join(x["text"] for x in sp).strip()
            if t and 216.0 < sp[0]["origin"][1] < 723.0 and ln["bbox"][0] < 340.0:
                out.append(dict(t=t, x=sp[0]["origin"][0], b=sp[0]["origin"][1], x1=ln["bbox"][2],
                                font=sp[0]["font"], size=round(sp[0]["size"], 2)))
    return out


P3 = p3_lines()
titles = [ln for ln in P3 if ln["font"].startswith("BarlowCondensed") and ln["size"] > 12]
nums = [ln for ln in P3 if ln["font"].startswith("SoulskiMono") and ln["x"] < 40]
assert len(titles) == len(nums) == 7, (len(titles), len(nums))
_ls_t = sum((t["x1"] - t["x"] - L.width(t["t"], "b800", t["size"], 0)) / (t["size"] * (len(t["t"]) - 1)) for t in titles) / 7
_ls_n = sum((n["x1"] - n["x"] - L.width(n["t"], "mono", n["size"], 0)) / (n["size"] * (len(n["t"]) - 1)) for n in nums) / 7
DT, DD = 10.0, -10.25
COL3_X1 = 340.0
for k, t in enumerate(titles):
    nxt = titles[k + 1]["b"] if k < 6 else 723.0
    rows = [ln for ln in P3 if t["b"] < ln["b"] < nxt and ln["x"] >= 61.0]
    wk1 = next(ln for ln in rows if ln["t"].startswith("Week 1:"))
    sup = next(ln for ln in rows if ln["size"] < 5 and wk1["b"] - 3.0 < ln["b"] < wk1["b"])
    desc = [ln for ln in rows if ln["font"].startswith("SoulskiSans-400") and ln["size"] > 7.4]
    gone = [t, nums[k]] + [ln for ln in rows if ln not in desc]
    for ln in gone + desc:
        rm(3, ln["x"], ln["x1"], ln["b"], ln["size"], top=0.8 if ln is t else 0.45, bottom=-0.05 if ln is t else 0.12)
    n = nums[k]
    text(3, n["x"], n["b"] + DT, n["t"], "mono", n["size"], GOLD, round(_ls_n, 4))
    text(3, t["x"], t["b"] + DT, t["t"], "b800", t["size"], INK2, round(_ls_t, 4), max_lines=1)
    day = wk1["t"].split(":", 1)[1].split()[0]                       # "Week 1: 1 February 2027" -> "1"
    date = f"{day}^^{sup['t']}^^ February 2027"
    _tw = L.width(t["t"], "b800", t["size"], _ls_t) - _ls_t * t["size"]
    text(3, t["x"] + _tw + 8.0, t["b"] + DT, date, "s400", 7.3, INK)
    for j, ln in enumerate(desc):
        if j < len(desc) - 1:   # justified: every line but the last fills the column
            html[3].append(L.line_html(L.runs(ln["t"], "s400", INK), ln["x"], ln["b"] + DD, ln["size"], 0, "justify",
                                       width=COL3_X1 - ln["x"]))
        else:
            text(3, ln["x"], ln["b"] + DD, ln["t"], "s400", ln["size"], INK)


# ---- every paragraph justified (client, 13 Dec 2026). The guide's own paragraphs keep their line breaks: each line
# but the last is re-set in its own fonts and colours, stretched to the paragraph's column; the last line stays.
SANS = {"SoulskiSans-400": "s400", "SoulskiSans-700": "s700"}


def para_lines(pno, x, y0, y1, x1):
    """The lines of a paragraph in the column x..x1, between baselines y0 and y1, in reading order."""
    out = []
    for b in doc[pno - 1].get_text("rawdict")["blocks"]:
        for ln in b.get("lines", []):
            sp = [s for s in ln["spans"] if s["chars"]]
            if not sp or not (x - 1.0 <= ln["bbox"][0] < x1):
                continue
            base = max(s["origin"][1] for s in sp)
            if y0 <= base <= y1:
                out.append(dict(b=base, x=ln["bbox"][0], x1=ln["bbox"][2], spans=ln["spans"]))
    # superscripts are lines of their own in PyMuPDF's reading: fold them into the line they sit on
    lines = []
    for ln in sorted(out, key=lambda d: d["b"]):
        if lines and ln["b"] - lines[-1]["b"] < 4.0:
            lines[-1]["spans"] = sorted(lines[-1]["spans"] + ln["spans"], key=lambda s: s["origin"][0])
            lines[-1]["b"] = max(lines[-1]["b"], ln["b"])
            lines[-1]["x"] = min(lines[-1]["x"], ln["x"])
            lines[-1]["x1"] = max(lines[-1]["x1"], ln["x1"])
        else:
            lines.append(ln)
    return lines


def justify_para(pno, x, y0, y1, x1, n_lines, ends_here=True):
    """ends_here=False: the paragraph's last line is one set by this script, so every line found here is stretched."""
    lines = para_lines(pno, x, y0, y1, x1)
    assert len(lines) == n_lines, (pno, x, [ln["b"] for ln in lines])
    assert abs(lines[0]["x"] - x) < 1.0, lines[0]["x"]
    for ln in (lines[:-1] if ends_here else lines):
        size = max(s["size"] for s in ln["spans"])
        # the line's characters left to right, each in its span's font and colour. A superscript ("th") is a span of
        # its own that sits in a gap of the main text, with a stray zero-width space at its left: that space goes.
        chars = [(c["origin"][0], c["c"], SANS[s["font"]] + ("^" if s["size"] < 0.8 * size else ""), f"#{s['color']:06x}")
                 for s in ln["spans"] for c in s["chars"]]
        sups = {round(cx, 1) for cx, _, fk, _ in chars if fk.endswith("^")}
        chars = sorted((ch for ch in chars if not (ch[1] == " " and round(ch[0], 1) in sups)), key=lambda ch: ch[0])
        runs = []
        for _, c, fk, col in chars:
            if runs and runs[-1][1:] == (fk, col):
                runs[-1] = (runs[-1][0] + c, fk, col)
            else:
                runs.append((c, fk, col))
        rm(pno, ln["x"], ln["x1"], ln["b"], size, top=0.7)
        html[pno].append(L.line_html(runs, ln["x"], ln["b"], size, 0, "justify", width=x1 - ln["x"]))
        print(f"p{pno} justified to {x1}: " + "".join(r[0] for r in runs)[:60])


justify_para(3, 38.5, 745.0, 775.0, 334.0, 2)      # Seven Days: the Week 2 note (the Please note beside it starts at 344)
justify_para(5, 238.1, 225.0, 250.0, 567.0, 2, ends_here=False)   # Other Experiences: Wellness (its last line is set above)
justify_para(5, 306.1, 770.0, 790.0, 552.6, 2)     # Other Experiences: Extend your week (the column ends at "Contact us")

for i, page in enumerate(doc, start=1):
    if remove[i]:
        for x0, x1, y0, y1 in remove[i]:
            page.add_redact_annot(pymupdf.Rect(x0, y0, x1, y1), fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                              text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    if remove_art[i]:
        for r in remove_art[i]:
            page.add_redact_annot(r, fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=pymupdf.PDF_REDACT_TEXT_NONE)

for i, page in enumerate(doc, start=1):
    after = set(lines_of(page))
    gone = [ln for ln in before[i - 1] if ln not in after]
    print(f"--- page {i}: {len(gone)} lines removed")
    missing = [e for e in expect_gone[i] if any((round(b, 1), round(x, 1)) == e for b, x, _ in after)]
    assert not missing, (i, missing)

ov = L.render([("".join(html[i])) for i in PAGES], WORK / "overlay-dec13.pdf")
for i, page in enumerate(doc, start=1):
    if html[i]:
        o = ov[i - 1]
        page.show_pdf_page(pymupdf.Rect(0, 0, o.rect.width, o.rect.height), ov, i - 1, overlay=True)
    for r, uri in LINKS[i]:
        page.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": uri})
for p, x, base, size in DOTS:
    page = doc[p - 1]
    x_end = ink_right(page, x, base - 0.6 * size, base - 0.05 * size)
    d = 0.2 * size
    page.draw_oval(pymupdf.Rect(x_end + 0.053 * size, base - 0.341 * size, x_end + 0.053 * size + d, base - 0.141 * size),
                   color=None, fill=hexrgb(GOLD), overlay=True)
    print(f"p{p} title dot at x {x_end + 0.053 * size:.1f}")

# the client's chapter order: Festival Pass, Accommodation, Seven Days, After Dark, Other Experiences, Book Now
doc.select([0, 1, 5, 2, 3, 4, 6])
doc.set_metadata({**doc.metadata, "modDate": pymupdf.get_pdf_now()})
doc.save(OUT, garbage=3, deflate=True)
print("saved", OUT)
