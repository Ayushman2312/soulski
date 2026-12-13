"""The three festival passes (client, 13 Dec 2026) in the poster guide, edited in place.

The Festival Pass (₹63,500, accommodation not included) is replaced by the Platinum Pass (₹1,05,000), the Gold Pass
(₹95,000, Most Popular) and the Silver Pass (₹65,000, Newly Introduced), each with accommodation included. The
original source PDF is gone, so this edits the last guide (Downloads/pdf12.pdf) the same way update_guide.py did:
old text and shapes out with redactions, new text and cards typeset by Chromium and stamped on top.

  p2  the tiles say what every pass includes; three pass cards, each in its metal, replace the ₹63,500 bar and
      the transfers note (no longer needed: accommodation is in every pass)
  p3  the client's "Please note" beside the Week 2 note
  p5  Snow Yoga and Sound Meditation are in the Platinum Pass
  p6  "THE ACCOMMODATION" only; the rooms bar and the four pass + room cards go (no passes or prices on this page).
      Under the Grand Mumtaz rooms, the client's three photos of the Silver Pass's 3-star property, torn-edge and
      grouped like the room photos

usage: python passes_dec13.py SRC.pdf FONTDIR OUT.pdf WORKDIR   (all absolute paths)"""
import pathlib
import sys

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from guidelib import WEB, Lib  # noqa: E402
import photos  # noqa: E402

WEB["nw450"] = ("SoulskiSerifDisplay-400i.ttf", 450)

SRC, FONTDIR, OUT, WORK = sys.argv[1], sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
WORK.mkdir(exist_ok=True)
L = Lib(FONTDIR)
L.calibrate(WORK)

NB = " "
INK, INK2, CREAM, MINT, MINT2, GOLD, GREY = "#14221c", "#12261f", "#f2f3ee", "#b9d3c6", "#dce9e2", "#d99a3a", "#5f7369"
LS = {"b800": -0.0155, "b900": -0.02, "mono": 0.14, "monoE": 0.158}

remove = {p: [] for p in range(1, 7)}      # text bands (x0, x1, y_top, y_bottom)
remove_art = {p: [] for p in range(1, 7)}  # vector shapes fully inside these rects go
html = {p: [] for p in range(1, 7)}
expect_gone = {p: [] for p in range(1, 7)}


def rm(p, x0, x1, base, size, top=0.45, bottom=0.12):
    remove[p].append((x0 - 0.6, x1 + 0.6, base - top * size, base - bottom * size))
    expect_gone[p].append((round(base, 1), round(x0, 1)))


def text(p, x, base, s, font, size, color, ls=0.0, width=None, lh=None, align="left", xr=None,
         bfont=None, bcolor=None, max_lines=None):
    lines = L.wrap(L.runs(s, font, color, bfont, bcolor), size, ls, width)
    if max_lines and len(lines) > max_lines:
        raise SystemExit(f"p{p}: {s[:50]!r} needs {len(lines)} lines, room for {max_lines}")
    for i, ln in enumerate(lines):
        html[p].append(L.line_html(ln, x, base + i * (lh or 0), size, ls, align, xr, width))
    return base + (len(lines) - 1) * (lh or 0), len(lines)


def box(p, x, y, w, h, css):
    html[p].append(f'<div style="position:absolute;left:{x:.3f}pt;top:{y:.3f}pt;width:{w:.3f}pt;height:{h:.3f}pt;{css}"></div>')


# ---- the three passes, from the website (data/soulski.json) ----
# each card in the metal it is named after: the website's own gradients (static/css/site.css, .pkc.tier-*)
METAL = {
    "platinum": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,255,255,.6) 44%,rgba(255,255,255,0) 60%),"
                        "linear-gradient(160deg,#FCFCFB 0%,#ECEBE7 30%,#D9DCDF 62%,#F3F4F5 100%)",
                     t=INK, t2="rgba(20,34,28,.7)", rl="rgba(20,34,28,.18)", edge="#c9ccd0"),
    "gold": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,248,222,.55) 44%,rgba(255,255,255,0) 60%),"
                    "linear-gradient(160deg,#F8E8B2 0%,#E4C36F 30%,#CDA246 62%,#F0D992 100%)",
                 t="#2A1F08", t2="rgba(42,31,8,.74)", rl="rgba(42,31,8,.22)", edge="#b98f3c"),
    "silver": dict(bg="linear-gradient(118deg,rgba(255,255,255,0) 28%,rgba(255,255,255,.5) 44%,rgba(255,255,255,0) 60%),"
                      "linear-gradient(160deg,#EEEFF0 0%,#CDD0D3 30%,#AEB2B6 62%,#E1E3E5 100%)",
                   t=INK, t2="rgba(20,34,28,.72)", rl="rgba(20,34,28,.22)", edge="#9da1a6"),
}
PASSES = [
    dict(slug="platinum", name="PLATINUM PASS", short="Platinum Pass", price="₹1,05,000", deposit="₹50,000", balance="₹55,000",
         badge="", star="4-STAR PROPERTY",
         has=["6-night accommodation in a 4-star property", "4x4 vehicle airport transfers", "Kashmiri Wazwan Dinner",
              "Kashmiri Sufi Night", "Après-Ski Party", "Yoga and Sound Meditation Sessions", "Dedicated Trip Captain"],
         hasnt=[], note=""),
    dict(slug="gold", name="GOLD PASS", short="Gold Pass", price="₹95,000", deposit="₹50,000", balance="₹45,000",
         badge="MOST POPULAR", star="4-STAR PROPERTY",
         has=["6-night accommodation in a 4-star property", "4x4 vehicle airport transfers", "Kashmiri Wazwan Dinner",
              "Après-Ski Party", "Dedicated Trip Captain"],
         hasnt=["Kashmiri Sufi Night", "Yoga and Sound Meditation Sessions"], note=""),
    dict(slug="silver", name="SILVER PASS", short="Silver Pass", price="₹65,000", deposit="₹30,000", balance="₹35,000",
         badge="NEWLY INTRODUCED", star="3-STAR PROPERTY",
         has=["6-night accommodation in a 3-star property (for property name and photos, contact our team)", "Airport transfers"],
         hasnt=["Kashmiri Wazwan Dinner", "Kashmiri Sufi Night", "Après-Ski Party", "Yoga and Sound Meditation Sessions",
                "Dedicated Trip Captain"],
         note="Contact our team for any add-ons in this pass (for example, the Après-Ski Party)."),
]
X0, X1, GAP = 28.5, 567.0, 9.0
CW = (X1 - X0 - 2 * GAP) / 3
NOTCH = 9.75
PAD = 11.25
CHECK = '<path d="M5 12.5l4.5 4.5L19 7.5"/>'
CROSS = '<path d="M7 7l10 10M17 7L7 17"/>'


def card(p, x, y, h, m):
    """A pass card in its metal: the guide's notched card shape, the website's gradient."""
    clip = f"clip-path:polygon(0 0,calc(100% - {NOTCH}pt) 0,100% {NOTCH}pt,100% 100%,0 100%)"
    box(p, x, y, CW, h, f"background:{m['edge']};{clip}")                      # a hairline edge in a darker metal
    html[p].append(f'<div style="position:absolute;left:{x + 0.6:.3f}pt;top:{y + 0.6:.3f}pt;width:{CW - 1.2:.3f}pt;'
                   f'height:{h - 1.2:.3f}pt;background:{m["bg"]};clip-path:polygon(0 0,calc(100% - {NOTCH - 0.25}pt) 0,'
                   f'100% {NOTCH - 0.25}pt,100% 100%,0 100%)"></div>')


def badge(p, xr, base_top, label):
    """The website's pill: pine, gold mono capitals."""
    size, ls, pad, h = 5.2, 0.14, 5.0, 11.0
    w = L.width(label, "mono6", size, ls) - ls * size + 2 * pad
    box(p, xr - w, base_top, w, h, f"background:{INK2};border-radius:{h / 2}pt")
    tb = base_top + h / 2 + 0.36 * size
    text(p, xr - w + pad, tb, label, "mono6", size, GOLD, ls)


def icon(p, x, base, path, color, size=6.2):
    top = base - 0.78 * size
    html[p].append(f'<svg style="position:absolute;left:{x:.3f}pt;top:{top:.3f}pt;width:{size}pt;height:{size}pt" viewBox="0 0 24 24" '
                   f'fill="none" stroke="{color}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round">{path}</svg>')


def hline(p, x0, x1, y, color, h=0.6):
    box(p, x0, y, x1 - x0, h, f"background:{color}")


# ================= PAGE 2 · In the pass =================
rm(2, 28.3, 293.5, 161.2, 11.5); rm(2, 28.3, 274.8, 175.5, 11.5)
LEAD2 = "Every festival pass includes all eight tiles below. Each\npass card shows what that pass adds and what it leaves out."
text(2, 28.3, 161.2, LEAD2, "nw450", 11.5, INK, 0, None, 14.3, max_lines=2)
for _ln in LEAD2.split("\n"):
    assert L.width(_ln, "nw450", 11.5, 0) < 320, _ln   # clear of the photo (x 329)

# the tiles: only what every pass includes (01, 04, 07 and 08 change; 02, 03, 05 and 06 already hold for every
# pass). Client, 13 Dec 2026: no pass-by-pass details in the tiles; the pass cards below carry those
TILES = [  # x, title baseline, old title right edge, new title (None = keep), first desc baseline, old last desc baseline, new desc
    (38.5, 220.5, 138.4, None, 231.8, 240.8, "5 days of skiing or snowboarding in Gulmarg, Kashmir."),
    (194.9, 304.5, 278.7, None, 315.8, 334.5,
     f"Srinagar (SXR) to Gulmarg: about 2{NB}hours."),
    (38.5, 472.5, 85.5, "ACCOMMODATION", 483.8, 502.5,
     "6 nights of accommodation with breakfast and dinner."),
    (194.9, 472.5, 253.9, "BONFIRE", 483.8, 483.8, "A bonfire night with the group, in every pass."),
]
for x, tb, tx1, title, b0, b1, desc in TILES:
    remove[2].append((x - 0.6, x + 129.5, b0 - 0.45 * 7.24, b1 - 0.12 * 7.24))
    text(2, x, b0, desc, "s400", 7.24, INK, 0, 128.5, 9.4, max_lines=3)
    if title:
        rm(2, x, tx1, tb, 11.4, top=0.8, bottom=-0.05)
        text(2, x, tb, title, "b800", 11.4, INK2, LS["b800"], max_lines=1)

# the ₹63,500 bar and the transfers note go
remove[2].append((28.0, 567.5, 528.0, 662.0))
remove_art[2].append(pymupdf.Rect(28.0, 532.0, 567.5, 600.0))   # the dark price bar
remove_art[2].append(pymupdf.Rect(28.0, 612.0, 31.0, 661.0))    # the note's gold bar

TOP2, BOT2 = 532.5, 801.0
for i, ps in enumerate(PASSES):
    m = METAL[ps["slug"]]
    x = X0 + i * (CW + GAP)
    lx, rx, w = x + PAD, x + CW - PAD, CW - 2 * PAD
    card(2, x, TOP2, BOT2 - TOP2, m)
    text(2, lx, TOP2 + 16.0, ps["star"], "mono", 5.6, m["t2"], 0.14)
    if ps["badge"]:
        badge(2, rx - 4.0, TOP2 + 8.5, ps["badge"])   # on the top row, clear of the name
    text(2, lx, TOP2 + 40.0, ps["name"], "b900", 19.0, m["t"], LS["b900"], max_lines=1)
    text(2, lx, TOP2 + 69.0, f"**₹**{ps['price'][1:]}", "b900", 27.0, m["t"], -0.01, bfont="s700", max_lines=1)
    _pw = L.width(ps["price"][1:], "b900", 27.0, -0.01) + L.width("₹", "s700", 27.0, -0.01)
    text(2, lx + _pw + 5.0, TOP2 + 69.0, "PER PERSON", "mono", 5.6, m["t2"], 0.14)
    _b, _ = text(2, lx, TOP2 + 84.0, f"Reserve with **{ps['deposit']}** per person. Pay the balance 30 days before the festival.",
                 "s400", 7.0, m["t2"], 0, w, 9.3, bfont="s700", bcolor=m["t"], max_lines=2)
    hline(2, lx, rx, _b + 7.5, m["rl"])
    y = _b + 20.5
    text(2, lx, y, "IN THIS PASS", "mono", 5.6, m["t2"], 0.14)
    y += 12.5
    for item in ps["has"]:
        icon(2, lx, y, CHECK, m["t"])
        y, _ = text(2, lx + 10.0, y, item, "s400", 7.0, m["t"], 0, w - 10.0, 9.3, max_lines=3)
        y += 11.0
    if ps["hasnt"]:
        y += 4.0
        text(2, lx, y, "NOT IN THIS PASS", "mono", 5.6, m["t2"], 0.14)
        y += 12.5
        for item in ps["hasnt"]:
            icon(2, lx, y, CROSS, m["t2"])
            y, _ = text(2, lx + 10.0, y, item, "s400", 7.0, m["t2"], 0, w - 10.0, 9.3, max_lines=2)
            y += 11.0
    if ps["note"]:
        hline(2, lx, rx, y - 4.0, m["rl"])
        y, _ = text(2, lx, y + 8.0, ps["note"], "s400", 6.8, m["t"], 0, w, 9.0, max_lines=3)
        y += 11.0
    assert y - 11.0 + 8.0 < BOT2, (ps["slug"], y)
    print(f"p2 {ps['slug']}: last baseline {y - 11.0:.1f} (card ends {BOT2})")

# ================= PAGE 3 · Seven days: the client's note =================
NOTE3_TOP, NOTE3_X = 736.0, 344.0
text(3, NOTE3_X + 10.0, 744.8, "PLEASE NOTE", "mono", 6.4, GOLD, LS["monoE"])
_n3, _nl3 = text(3, NOTE3_X + 10.0, 758.2,
                 "**Each festival pass has a different set of inclusions.** We request all guests to carefully review the "
                 "inclusions of their preferred pass before making a booking. Experiences, services and amenities may vary "
                 "depending on the pass selected.", "s400", 7.55, INK, 0, X1 - NOTE3_X - 10.0, 10.1, bfont="s700", bcolor=INK2,
                 max_lines=5)
assert _n3 + 3.0 < 812.0, _n3
box(3, NOTE3_X, NOTE3_TOP, 2.0, _n3 + 3.5 - NOTE3_TOP, f"background:{GOLD}")
print(f"p3 note: {_nl3} lines, last baseline {_n3:.1f}")

# ================= PAGE 5 · Wellness: in the Platinum Pass =================
rm(5, 238.1, 288.2, 252.0, 7.99)
text(5, 238.1, 252.0, "Platinum Pass.", "s400", 7.99, INK)

# ================= PAGE 6 · The accommodation =================
# client, 13 Dec 2026: the title is just "THE ACCOMMODATION" (the dot moves to its end); the rooms bar and the pass
# cards go (no passes or prices on this page)
rm(6, 28.29, 208.61, 123.75, 53.29, top=0.45, bottom=-0.04)   # lower half only: the lines overlap
remove_art[6].append(pymupdf.Rect(209.8, 105.3, 221.3, 116.7))           # the gold dot after AND COST
_dx = 413.82 + (210.3 - 208.61)                                           # same gap after the last letter
box(6, _dx, 105.8 - (123.75 - 79.5), 10.5, 10.4, f"background:{GOLD};border-radius:50%")
remove[6].append((28.0, 567.5, 428.0, 479.0))                            # the rooms bar's text
remove_art[6].append(pymupdf.Rect(28.0, 427.5, 567.5, 478.7))            # and its panels
remove[6].append((28.0, 567.5, 489.0, 677.0))                            # the four pass + room cards
remove_art[6].append(pymupdf.Rect(28.0, 489.0, 567.5, 677.0))

# the client's photos of the Silver Pass's 3-star property, grouped like the Grand Mumtaz room photos above (a
# large photo and two stacked beside it), torn-edge with drop shadows and a slight lean; a gold label above
IMG6 = pathlib.Path(__file__).resolve().parents[1] / "assets" / "img" / "stay" / "three-star"
PH6_LABEL_B, PH6_TOP, PH6_H = 446.0, 454.0, 215.0
PH6_BIG_W = round(PH6_H * 1320 / 980, 2)                                  # the bedroom photo, uncropped
PH6_SMALL_X, PH6_SMALL_H = X0 + PH6_BIG_W + GAP, (PH6_H - GAP) / 2
PH6_SMALL_W = X1 - PH6_SMALL_X
text(6, X0, PH6_LABEL_B, "SILVER PASS · 3-STAR PROPERTY", "mono", 6.4, GOLD, LS["monoE"])
photo_jobs = [  # page, x, y, w, h, template (a guide photo of that shape: its torn edge and shadow), file, crop, lean
    (6, X0, PH6_TOP, PH6_BIG_W, PH6_H, 891, IMG6 / "room-1-bed.jpg", dict(), -0.6),
    (6, PH6_SMALL_X, PH6_TOP, PH6_SMALL_W, PH6_SMALL_H, 893, IMG6 / "room-2-tv.jpg", dict(fy=0.45), 0.8),
    # the bottom of the column holds two photos side by side: the dining hall and the window view (client, 13 Dec)
    (6, PH6_SMALL_X, PH6_TOP + PH6_SMALL_H + GAP, (PH6_SMALL_W - GAP) / 2, PH6_SMALL_H, 895, IMG6 / "dining-hall.jpg",
     dict(fx=0.42, fy=0.55), -0.7),
    (6, PH6_SMALL_X + (PH6_SMALL_W + GAP) / 2, PH6_TOP + PH6_SMALL_H + GAP, (PH6_SMALL_W - GAP) / 2, PH6_SMALL_H, 893,
     IMG6 / "window-view.webp", dict(fy=0.45), 0.9),
]

# ================= the chapter's new name on the cover and in page 5's footer (client, 13 Dec 2026) =================
# cover contents: "ACCOMMODATION & COST" -> "ACCOMMODATION" (the second line goes, like the one-line items)
rm(1, 496.8, 529.4, 768.75, 12.49)
# page 5 footer: Next up -> THE ACCOMMODATION; label, arrow and "NEXT UP" sit flush right, as on every page
rm(5, 396.28, 427.48, 830.25, 6.05); rm(5, 447.53, 566.03, 830.25, 6.05)
remove_art[5].append(pymupdf.Rect(434.5, 824.3, 441.4, 831.2))
_lab5 = "THE ACCOMMODATION"
_ax5 = 567.0 - len(_lab5) * 6.05 * (0.6 + 0.16) - 6.5 - 6.0             # the arrow's left edge, as update_guide.py sets it
text(5, 0, 830.25, _lab5, "mono", 6.05, GOLD, 0.16, align="right", xr=567.0)
html[5].append(f'<svg style="position:absolute;left:{_ax5:.3f}pt;top:824.72pt;width:6pt;height:6pt" viewBox="0 0 6 6">'
               f'<path d="M0 0L6 3L0 6Z" fill="#d9993a"/></svg>')
text(5, 0, 830.25, "NEXT UP", "mono", 6.05, GOLD, 0.16, align="right", xr=_ax5 - 6.5)

# ================= apply =================
def lines_of(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t:
                out.append((round(ln["spans"][0]["origin"][1], 1), round(ln["bbox"][0], 1), t))
    return out


doc = pymupdf.open(SRC)
before = [lines_of(p) for p in doc]

# the new torn-edge photos, made from one of the guide's own photos' edge and shadow (read before any redaction)
for k, (p, x, y, w, h, tpl, src, kw, deg) in enumerate(photo_jobs):
    png = WORK / f"p{p}-photo-{k}.png"
    bw, bh, ox, oy = photos.torn(doc, tpl, str(src), w, h, png, **kw)
    html[p].append(
        f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{x - ox:.3f}pt;top:{y - oy:.3f}pt;'
        f'width:{bw:.3f}pt;height:{bh:.3f}pt;transform-origin:{ox + w / 2:.3f}pt {oy + h / 2:.3f}pt;'
        f'transform:rotate({deg}deg)">')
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
    for g in gone:
        print("   ", g)
    missing = [e for e in expect_gone[i] if any((round(b, 1), round(x, 1)) == e for b, x, _ in after)]
    assert not missing, (i, missing)

ov = L.render([("".join(html[i])) for i in range(1, 7)], WORK / "overlay-dec13.pdf")
for i, page in enumerate(doc, start=1):
    if html[i]:
        o = ov[i - 1]
        page.show_pdf_page(pymupdf.Rect(0, 0, o.rect.width, o.rect.height), ov, i - 1, overlay=True)
doc.set_metadata({**doc.metadata, "modDate": pymupdf.get_pdf_now()})
doc.save(OUT, garbage=3, deflate=True)
print("saved", OUT)
