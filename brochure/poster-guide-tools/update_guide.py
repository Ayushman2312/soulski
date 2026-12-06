"""Update the wording of soulski-guide-2027.pdf to the website's current content, keeping its design.

usage: python update_guide.py SRC.pdf FONTDIR OUT.pdf WORKDIR   (all absolute paths)
SRC is always Downloads/soulski-guide-2027-original.pdf; FONTDIR is brochure/assets/fonts."""
import pathlib
import re
import sys

import pymupdf

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(pathlib.Path(__file__).parent))
from guidelib import WEB, Lib, PAGE_W, PAGE_H  # noqa: E402

WEB["nw450"] = ("SoulskiSerifDisplay-400i.ttf", 450)  # the original's lead italic: Newsreader 450, optical size auto

SRC, FONTDIR, OUT, WORK = sys.argv[1], sys.argv[2], sys.argv[3], pathlib.Path(sys.argv[4])
WORK.mkdir(exist_ok=True)
L = Lib(FONTDIR)
L.calibrate(WORK)

NB = " "
DOT = NB + "· "  # " · " that never starts a line

# colours of the original
INK, INK2, CREAM, MINT, MINT2, GOLD, GREY = "#14221c", "#12261f", "#f2f3ee", "#b9d3c6", "#dce9e2", "#d99a3a", "#5f7369"
LS = {"b800": -0.0155, "b800L": -0.02, "b900": -0.02, "b900XL": -0.04, "mono": 0.14, "monoF": 0.16, "monoE": 0.158}

remove = {p: [] for p in range(1, 7)}      # text bands: (x0, x1, y_top, y_bottom)
remove_art = {p: [] for p in range(1, 7)}  # vector shapes fully inside these rects are removed
shapes = {p: [] for p in range(1, 7)}
html = {p: [] for p in range(1, 7)}
expect_gone = {p: [] for p in range(1, 7)}  # original lines that must disappear (checked afterwards)


def rm(p, x0, x1, base, size, top=0.45, bottom=0.12):
    remove[p].append((x0 - 0.6, x1 + 0.6, base - top * size, base - bottom * size))
    expect_gone[p].append((round(base, 1), round(x0, 1)))


def text(p, x, base, s, font, size, color, ls=0.0, width=None, lh=None, align="left", xr=None,
         bfont=None, bcolor=None, max_lines=None, justify=False):
    """Typeset s (wrapped to width) with its first baseline at base. Returns the last baseline.
    justify: every line but the last is stretched to the full width."""
    lines = L.wrap(L.runs(s, font, color, bfont, bcolor), size, ls, width)
    if max_lines and len(lines) > max_lines:
        raise SystemExit(f"p{p}: {s[:50]!r} needs {len(lines)} lines, room for {max_lines}")
    for i, ln in enumerate(lines):
        _al = "justify" if justify and i < len(lines) - 1 else align
        html[p].append(L.line_html(ln, x, base + i * (lh or 0), size, ls, _al, xr, width))
    return base + (len(lines) - 1) * (lh or 0), len(lines)


def rule(p, x0, x1, y, rgb, opacity, h=0.75):
    shapes[p].append(("rect", pymupdf.Rect(x0, y, x1, y + h), rgb, opacity))


def hexrgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


# ============ PAGE 1 · cover: contents item 05 ============
# the chapter label at the top right of every page goes (client, 3 Dec 2026)
for _p in range(1, 7):
    remove[_p].append((455.0, 567.5, 15.0 - 0.45 * 6.05, 15.0 - 0.12 * 6.05))

# ---- cover, centred (client, 3 Dec 2026, round 4) ----
# logo, eyebrow and SOULSKI sit on the page's centre line; the skier is centred between SOULSKI and the
# festival title; the festival title, dates and place are centred above the snow ridge.
CX = PAGE_W / 2
remove[1].append((44.0, 196.0, 91.0, 100.5))     # FESTIVAL PASS GUIDE · SEASON 01
remove[1].append((44.0, 348.0, 85.0, 218.0))     # SOULSKI
remove[1].append((27.5, 230.0, 500.0, 640.0))    # HIMALAYAN / SKI FESTIVAL / dates / place line
remove[1].append((30.5, 41.0, 400.0, 563.0))     # the vertical "ski by day" line
# round 10 (client, 4 Dec 2026): the cover reads "Social Ski Club [logo] presents SOULSKI"; the guide's title moves
# to the vertical line on the left, in place of "Ski by day. Après by night."
text(1, 0, 101.5, "presents", "nw450", 12.0, "#d6be8a", 0.01, align="center")
text(1, 0, 195.0, "SOULSKI", "b900", 107.71, CREAM, LS["b900XL"], align="center")
# round 5 (client, 3 Dec 2026): HIMALAYAN SKI FESTIVAL is small and light, tucked under "SKI" and flush with
# SOULSKI's right edge (ink ends at x 448.2, letters at y 118-194.75). Chromium adds letter-spacing after the
# last letter too, so the right edge is pushed out by one letter-space.
SOULSKI_R = 448.2
FEST_SIZE, FEST_LS = 11.0, 0.16
# round 7 (client, 3 Dec 2026): in gold, the colour of the Book Now button
text(1, 0, 208.5, "HIMALAYAN SKI FESTIVAL", "b500", FEST_SIZE, GOLD, FEST_LS, align="right",
     xr=SOULSKI_R + FEST_LS * FEST_SIZE + 0.3)
DATES_B = 578.0  # dates, centred between the skier and the snow ridge
text(1, 0, DATES_B, "1^^st^^–7^^th^^ & 5^^th^^–11^^th^^ FEB 2027", "b900", 23.81, CREAM, -0.02, align="center")
text(1, 0, DATES_B + 16.0, "GULMARG, KASHMIR · 25 GUESTS A WEEK", "mono", 6.49, "#d6be8a", 0.155, align="center")
_k = L.k["mono"] * 6.6
html[1].append(f'<div style="position:absolute;left:39.0pt;top:545.0pt;transform-origin:0 0;transform:rotate(-90deg)">'
               f'<div class="l" style="left:0;top:{-_k:.3f}pt;font-size:6.6pt;letter-spacing:0.28em">'
               f'<span style="font-family:\'mono\';color:{GOLD}">FESTIVAL PASS GUIDE · SEASON 01</span></div></div>')
# where the skier and logo go (applied to the cover's content stream below)
SKIER_BOX = (230.6, 112.8, 621.9, 471.7)   # visible skier + snow patch at full size (from the image masks)
SKIER_S = 0.9
SKIER_TOP = 207.0
SKIER_T = (CX - SKIER_S * (SKIER_BOX[0] + SKIER_BOX[2]) / 2, SKIER_TOP - SKIER_S * SKIER_BOX[1])
LOGO_S = 1.4                                 # Social Ski Club logo: 119.25 x 27 pt originally, at (45, 45)
LOGO_T = (CX - LOGO_S * (45 + 119.25 / 2), 40.0 - LOGO_S * 45)

# client, 3 Dec 2026 (round 3): the top-left "SOULSKI — BY SOCIAL SKI CLUB" tag and its gold dot go from the cover
remove[1].append((40.5, 166.5, 15.0 - 0.45 * 6.05, 15.0 - 0.12 * 6.05))
remove_art[1].append(pymupdf.Rect(28.0, 9.3, 35.7, 16.3))

# cover contents: centred columns under a small heading, each with the website's own icon on a pine badge
remove[1].append((27.0, 530.0, 712.0, 752.5))
SITE_ICONS = {
    "ticket": '<path d="M3 8a2 2 0 0 0 0 4v4h18v-4a2 2 0 0 1 0-4V4H3Z" transform="translate(0 2)"/><path d="M14 6v12" stroke-dasharray="2 2"/>',
    "cal": '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
    "music": '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
    "spa": '<path d="M12 20c-4 0-7-2.5-7-6 2.5 0 5 1 7 3 2-2 4.5-3 7-3 0 3.5-3 6-7 6Z"/><path d="M12 17c-1.6-2-2.5-4-2.5-6.5S11 5 12 4c1 1 2.5 4 2.5 6.5S13.6 15 12 17Z"/>',
    "bed": '<path d="M3 18V7M3 13h18v5M21 18v-3a3 3 0 0 0-3-3h-8v1"/><circle cx="6.5" cy="10.5" r="1.8"/>',
}
# each item says plainly what its chapter is (client, 3 Dec 2026)
NAV = [("ticket", "INCLUSIONS", ""), ("cal", "7 DAYS", ""), ("music", "AFTER DARK", ""),
       ("spa", "OTHER", "EXPERIENCES"), ("bed", "ACCOMMODATION", "& COST")]
HEAD_B = 683.0
_head = "WHAT’S INSIDE THIS GUIDE"
text(1, 0, HEAD_B, _head, "mono", 7.2, GOLD, 0.2, align="center")
_hw = L.width(_head, "mono", 7.2, 0.2) - 0.2 * 7.2
rule(1, 28.5, CX - _hw / 2 - 12.0, HEAD_B - 2.6, hexrgb(GOLD), 0.8, 0.6)
rule(1, CX + _hw / 2 + 12.0, 567.0, HEAD_B - 2.6, hexrgb(GOLD), 0.8, 0.6)
BADGE, ICON, NAV_TOP = 30.0, 15.0, 697.0
COLW = (567.0 - 28.3) / 5
for i, (ic, l1, l2) in enumerate(NAV):
    cx = 28.3 + COLW * (i + 0.5)
    html[1].append(
        f'<svg style="position:absolute;left:{cx - BADGE / 2:.3f}pt;top:{NAV_TOP}pt;width:{BADGE}pt;height:{BADGE}pt" viewBox="0 0 30 30">'
        f'<circle cx="15" cy="15" r="15" fill="{INK2}"/>'
        f'<g transform="translate({(BADGE - ICON) / 2} {(BADGE - ICON) / 2}) scale({ICON / 24})" fill="none" stroke="{GOLD}" '
        f'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{SITE_ICONS[ic]}</g></svg>')
    for j, (t, f, sz, col, ls, b) in enumerate([(f"{i + 1:02d}", "mono", 7.0, GOLD, LS["mono"], NAV_TOP + 43.0),
                                                 (l1, "b800", 12.5, INK2, LS["b800L"], NAV_TOP + 58.0),
                                                 (l2, "b800", 12.5, INK2, LS["b800L"], NAV_TOP + 72.0)]):
        if t:
            w = L.width(t, f, sz, ls) - ls * sz
            text(1, cx - w / 2, b, t, f, sz, col, ls)

# ============ PAGE 2 · In the pass ============
rm(2, 28.3, 346.1, 161.2, 11.5); rm(2, 28.3, 252.2, 175.5, 11.5)
text(2, 28.3, 161.2, "The full festival on the mountain. Accommodation is not\nincluded and can be booked separately, at extra cost.",
     "nw450", 11.5, INK, 0, None, 14.3, max_lines=2)

CARDS = [  # (x, first desc baseline, old last baseline, new text)
    (38.5, 231.8, 250.5, "4 days of skiing or snowboarding in Gulmarg, Kashmir."),
    (194.9, 231.8, 250.5, "Personal instructor for beginners and intermediate skiers / snowboarders."),
    (38.5, 315.8, 334.5, "Equipment: helmet, goggles, snowboard / ski, ski poles, gloves and boots."),
    (194.9, 315.8, 334.5, f"4x4 vehicle airport transfers, Srinagar (SXR) to Gulmarg: about 2{NB}hours."),
    (38.5, 399.8, 408.8, "Daily transfer from the hotel to the ski slope / Gondola and back."),
    (194.9, 399.8, 418.5, "1-time complimentary Gondola pass for Phase 1."),
    (38.5, 483.8, 502.5, "Bonfire, Kashmiri Sufi Night, Kashmiri Wazwan Dinner and the Après Ski Party."),
    (194.9, 483.8, 502.5, "Yoga and Sound Meditation sessions."),
]
for x, b0, b1, s in CARDS:
    remove[2].append((x - 0.6, x + 129.5, b0 - 0.45 * 7.24, b1 - 0.12 * 7.24))
    text(2, x, b0, s, "s400", 7.24, INK, 0, 128.5, 9.4, max_lines=3)

# card titles (client, 3 Dec 2026)
for _x, _b, _x1, _t in ((38.5, 221.2, 120.6, "SKIING / SNOWBOARDING"), (38.5, 305.2, 87.1, "GEAR"),
                        (194.9, 305.2, 288.7, "AIRPORT TRANSFERS")):
    rm(2, _x, _x1, _b, 11.4, top=0.8, bottom=-0.05)
    text(2, _x, _b, _t, "b800", 11.4, INK2, LS["b800"], max_lines=1)
rm(2, 210.7, 522.3, 570.8, 7.6); rm(2, 210.7, 436.7, 581.2, 7.6)
text(2, 210.7, 570.8, "Reserve with **₹30,000** per person. Pay the balance 30 days before the festival. "
     "Nothing is charged when you send a booking. We confirm availability first.",
     "s400", 7.6, MINT2, 0, 327, 10.4, bfont="s700", bcolor=CREAM, max_lines=2)

# round 12 (client, 6 Dec 2026): the small "Not in the pass: ..." lines under the price go; Please note moves up
rm(2, 28.3, 562.6, 612.8, 6.7); rm(2, 28.3, 114.3, 622.5, 6.7)

# "Please note": the website's transfer note, word for word (data/soulski.json package note)
NOTE_TOP = 614.0
text(2, 38.5, NOTE_TOP + 8.5, "PLEASE NOTE", "mono", 6.4, GOLD, LS["monoE"])
_nl, _ = text(2, 38.5, NOTE_TOP + 21.0, "Guests staying outside SoulSki’s partner accommodation will only be provided with airport transfers "
              "and daily transfers between their hotel and the ski slopes/Gondola. Transfers for Après-Ski and all other events and "
              "activities hosted at SoulSki’s partner accommodation or at any other venue must be arranged by the guests themselves.",
              "s400", 7.6, INK, 0, 528.0, 10.4, max_lines=4)
shapes[2].append(("rect", pymupdf.Rect(28.5, NOTE_TOP, 30.5, _nl + 3.5), hexrgb(GOLD), 1.0))

# ============ PAGE 3 · Seven days ============
rm(3, 28.3, 308.8, 159.0, 10.99); rm(3, 28.3, 164.1, 173.2, 10.99)
# round 13 (client, 6 Dec 2026): the two weeks are listed one per line, "Week 1: dates" then "Week 2: dates"
text(3, 28.3, 159.0, "Two weeks to choose from:\n**Week 1:** 1^^st^^–7^^th^^ February 2027\n**Week 2:** 5^^th^^–11^^th^^ February 2027\n"
     "Twenty-five guests each week. Below is the Week 1 plan.", "nw450", 10.99, INK, 0, None, 14.2,
     bfont="nw500", bcolor=INK2, max_lines=4)

# the day list is re-set from the website's Week 1 plan (rows grow with the text, as the original's rows do)
remove[3].append((27.5, 346.5, 196.0, 541.0))
expect_gone[3] += [(y, x) for y, x in []]
for y in (192.8, 245.2, 288.8, 341.2, 384.8, 437.2):
    remove_art[3].append(pymupdf.Rect(28.0, y - 0.3, 346.3, y + 1.1))
remove_art[3].append(pymupdf.Rect(28.0, 490.0, 346.3, 545.0))
DAYS = [
    ("THE SNOW ARRIVAL", ["4x4 transfers from Srinagar to Gulmarg & hotel check-in", "Festival registration, pass & wristband collection",
                          "Ski/Snowboard equipment fitting", "Ice-breaking session & Community introduction"]),
    ("FIRST TRACKS", ["Skiing & Snowboarding lessons", "Guided Intermediate & Pro sessions", "Bonfire & Après Ski"]),
    ("THE WELLNESS EDIT", ["Snow Yoga", "Skiing & Snowboarding lessons", "Guided Intermediate & Pro sessions", "Spa & Recovery Session"]),
    # days 4 and 5 swapped, and the folk night is the Kashmiri Sufi Night (client, 3 Dec 2026)
    ("THE MOUNTAIN TRIBE", ["Snow Yoga", "Skiing & Snowboarding lessons", "Guided Intermediate & Pro sessions", "Après Ski Night"]),
    ("KASHMIRI APRÈS SKI", ["Sound Meditation / Yoga", "Skiing & Snowboarding lessons", "Guided Intermediate & Pro sessions",
                            "Kashmiri Sufi Night", "Traditional Kashmiri Wazwan Dinner"]),
    ("THE GRAND APRÈS SKI", ["Community Games", "The most awaited Après Ski Party"]),
    ("UNTIL WE MEET AGAIN", ["Hotel checkout", "4x4 transfers to Srinagar Airport"]),
]
DIV = hexrgb("#13211b")
d = 215.2  # the lead is four lines now
rule(3, 28.5, 345.8, d, DIV, 0.1804)
# round 12 (client, 6 Dec 2026): under each day's title, "Week 1: date" and on the next line "Week 2: date".
# Week 1 runs in the order shown (1-7 Feb). Week 2 has the same days in another order; its dates are the website's
# Week 2 plan (ItineraryDay, week 2), matched by day.
WEEK2_FEB = {"THE SNOW ARRIVAL": 5, "THE GRAND APRÈS SKI": 6, "FIRST TRACKS": 7, "THE WELLNESS EDIT": 8,
             "THE MOUNTAIN TRIBE": 9, "KASHMIRI APRÈS SKI": 10, "UNTIL WE MEET AGAIN": 11}


def ordinal(n):
    return f"{n}^^{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}^^"


for i, (title, items) in enumerate(DAYS):
    text(3, 28.3, d + 18.4, f"{i + 1:02d}", "mono", 7.0, GOLD, LS["mono"])
    text(3, 61.5, d + 20.6, title, "b800", 12.59, INK2, LS["b800L"])
    for j, (wk, day) in enumerate(((1, i + 1), (2, WEEK2_FEB[title]))):
        text(3, 61.5, d + 31.1 + j * 9.4, f"**Week {wk}:** {ordinal(day)} February 2027", "s400", 7.3, INK, 0,
             bfont="s700", bcolor=INK2, max_lines=1)
    last, _ = text(3, 61.5, d + 31.1 + 2 * 9.4 + 2.2, DOT.join(it.replace(" ", NB) if len(it) <= 24 else it[::-1].replace(" ", NB, 1)[::-1] for it in items),
                   "s400", 7.55, INK, 0, 284.0, 9.8)
    d = last + 12.0
    rule(3, 28.5, 345.8, d, DIV, 0.1804)
DAY_LIST_END = d

# Week 2 note under the day list
_t = d + 14.0
text(3, 38.5, _t + 8.5, "NOTE", "mono", 6.4, GOLD, LS["monoE"])
_wl, _ = text(3, 38.5, _t + 21.0, "**Week 2 (5^^th^^–11^^th^^ February 2027)** offers the same experience as Week 1, "
              "with only a change in the order of activities.", "s400", 7.55, INK, 0, 300.0, 10.4,
              bfont="s700", bcolor=INK2, max_lines=3)
shapes[3].append(("rect", pymupdf.Rect(28.5, _t, 30.5, _wl + 3.5), hexrgb(GOLD), 1.0))
WEEK2_END = _wl

# both stickers (Skiing & Snowboarding, The Grand Après Ski Party) are removed
remove[3].append((353.0, 580.0, 632.0, 802.0))
remove_art[3].append(pymupdf.Rect(353.0, 632.0, 580.5, 802.5))

# ============ PAGE 4 · After dark ============
rm(4, 28.3, 230.4, 166.5, 13.0)
text(4, 28.3, 166.5, "Ski by the day, après by the night.", "nw450", 13.0, MINT, 0, max_lines=1)

# the six described items become five titles, set as a line-up (client, 3 Dec 2026)
remove[4].append((27.5, 567.5, 475.0, 660.0))
remove_art[4].append(pymupdf.Rect(28.0, 466.5, 567.5, 603.0))
# round 5 (client, 3 Dec 2026): Other Post Dinner Après moves below the Grand Après Ski Party and stays white;
# the Grand Après Ski Party stays gold
LINEUP = ["BONFIRE NIGHT", "COMMUNITY GAMES", "KASHMIRI SUFI NIGHT", "THE GRAND APRÈS SKI PARTY", "OTHER POST DINNER APRÈS"]
LINEUP_GOLD = "THE GRAND APRÈS SKI PARTY"
RULE4 = hexrgb("#b9d3c6")
ROW0, ROWH = 494.0, 57.0
rule(4, 28.5, 567.0, ROW0, RULE4, 0.2784)
for i, t in enumerate(LINEUP):
    top = ROW0 + i * ROWH
    text(4, 28.3, top + 37.0, f"{i + 1:02d}", "mono", 7.5, GOLD, LS["mono"])
    text(4, 64.0, top + 39.5, t, "b900", 29.0, GOLD if t == LINEUP_GOLD else CREAM, LS["b900"], max_lines=1)
    rule(4, 28.5, 567.0, top + ROWH, RULE4, 0.2784)
# footer: Next up -> the renamed chapter
rm(4, 451.5, 482.7, 830.2, 6.05); rm(4, 502.7, 566.0, 830.2, 6.05)
remove_art[4].append(pymupdf.Rect(489.5, 824.0, 497.5, 831.5))
_lab = "OTHER EXPERIENCES"
_ax = 567.0 - len(_lab) * 6.05 * (0.6 + LS["monoF"]) - 6.5 - 6.0
text(4, 0, 830.2, _lab, "mono", 6.05, GOLD, LS["monoF"], align="right", xr=567.0)
shapes[4].append(("tri", _ax, hexrgb("#d9993a")))
text(4, 0, 830.2, "NEXT UP", "mono", 6.05, GOLD, LS["monoF"], align="right", xr=_ax - 6.5)

# ============ PAGE 5 · The other half ============
# "The Other Half" is now "Other Experiences" (client, 3 Dec 2026); the gold full stop follows the new word
for _b, _x1 in ((84.8, 246.3), (132.8, 132.3)):
    remove[5].append((27.5, _x1 + 1.0, _b - 0.75 * 58.11, _b + 0.05 * 58.11)); expect_gone[5].append((_b, 28.3))
remove_art[5].append(pymupdf.Rect(133.5, 111.5, 147.0, 125.5))
text(5, 28.3, 84.8, "OTHER", "b900", 58.11, INK, LS["b900XL"])
text(5, 28.3, 132.8, "EXPERIENCES", "b900", 58.11, INK, LS["b900XL"])
_end = 28.3 + L.width("EXPERIENCES", "b900", 58.11, LS["b900XL"]) - LS["b900XL"] * 58.11
shapes[5].append(("circle", (_end + 1.9 + 6.0, 118.5), 6.0, hexrgb("#d99a3a")))
rm(5, 28.3, 365.5, 150.0, 12.0)
text(5, 28.3, 150.0, "Not just a ski trip, but a festival full of experiences.", "nw450", 12.0, INK, 0, max_lines=1)
# round 9 (client, 3 Dec 2026): the small "IN THE PASS" lines above Wellness and Culture & the Table go; Wellness
# moves up so the Sound Meditation and Spa & Massage photos fit under it, beside the yoga photo
rm(5, 238.1, 290.5, 274.5, 6.4)
rm(5, 238.1, 301.0, 293.2, 16.5, top=0.8, bottom=-0.05)
rm(5, 238.1, 560.5, 308.2, 7.99); rm(5, 238.1, 561.7, 318.8, 7.99); rm(5, 238.1, 293.9, 330.0, 7.99)
WELL_B = 215.0
text(5, 238.1, WELL_B, "WELLNESS", "b900", 16.5, INK2, LS["b900"], max_lines=1)
_wl5, _ = text(5, 238.1, WELL_B + 15.0, "Slow down, recharge and reconnect with yourself through mindful experiences surrounded by the "
               "Himalayan snow. Snow Yoga and Sound Meditation are in the Festival Pass.",
               "s400", 7.99, INK, 0, 326.0, 10.9, max_lines=3)
WELL_PH_TOP, WELL_PH_H, WELL_GAP = _wl5 + 14.0, 118.0, 12.0
WELL_PH_W = (567.0 - 238.1 - WELL_GAP) / 2
WELL_PHOTOS = [("a-sound.jpg", "SOUND MEDITATION", 124, dict(fx=0.42), -0.8),   # the website's own photos
               ("a-spa.jpg", "SPA & MASSAGE", 98, dict(fx=0.5), 0.9)]
# their names are tags on the photos, like every other photo label (round 14, see photo_tag)
rm(5, 28.3, 124.4, 506.2, 6.4)
# Culture: the Sufi Night now lives on the After Dark page, so this is the Wazwan dinner only
rm(5, 28.3, 303.9, 539.2, 7.99); rm(5, 28.3, 269.9, 550.5, 7.99)
text(5, 28.3, 539.2, "Experience the soul of Kashmir through its traditional Kashmiri Wazwan dinner.",
     "s400", 7.99, INK, 0, 305.0, 11.3, max_lines=2)
# add-ons panel
# round 11 (client, 4 Dec 2026): the website's Snowmobile, ATV and Ice Skating photos sit in a row at the top right
# of the panel, beside its heading. The panel grows down into the free space above the footer (extension drawn in
# the panel's own colour), and the heading and the four rows move down to make room, unchanged.
PH5_TOP, PH5_H, PH5_GAP, PH5_X0, PH5_X1 = 632.0, 64.0, 9.0, 215.0, 552.0
PH5_W = (PH5_X1 - PH5_X0 - 2 * PH5_GAP) / 3
ADDON_PHOTOS = [("c-snowmobile-wide.webp", 124, dict(fx=0.5), -0.9), ("c-atv-wide.webp", 98, dict(fx=0.5), 0.7),
                ("c-skating-wide.webp", 76, dict(fx=0.5, fy=0.6), -0.6)]
D5 = PH5_TOP + PH5_H + 10.0 - 669.8                       # rows move down (first rule was at 669.8)
PANEL5_BOTTOM = 762.8 + D5
assert PANEL5_BOTTOM < 813.8 - 12, PANEL5_BOTTOM         # clear of the footer rule
shapes[5].append(("rect", pymupdf.Rect(28.5, 762.3, 567.0, PANEL5_BOTTOM),
                  (0.0706000030040741, 0.14900000393390656, 0.12160000205039978), 1.0))
for _y in (669.8, 708.8):                                  # the row rules, redrawn lower
    remove_art[5].append(pymupdf.Rect(42.0, _y - 0.5, 553.0, _y + 1.2))
    for _x0, _x1 in ((42.8, 289.5), (306.0, 552.0)):
        rule(5, _x0, _x1, _y + D5, hexrgb(MINT), 0.3019999861717224, 0.7)
remove[5].append((42.5, 553.0, 633.0, 662.0))              # eyebrow + heading
remove[5].append((42.5, 553.0, 675.0, 750.0))              # the four rows
text(5, 43.1, PH5_TOP + PH5_H - 17.5, "PRICED APART FROM THE PASS", "mono", 6.4, GOLD, LS["monoE"])
text(5, 43.1, PH5_TOP + PH5_H - 0.5, "ADD-ONS", "b900", 16.0, CREAM, LS["b900"])
ADDONS5 = [(43.1, 289.1, "SNOWMOBILE RIDE", "₹2,500 / rider", "Fast laps across the open meadows with a guide."),
           (306.1, 552.2, "ATV RIDE", "₹2,500 / rider", "Quad bikes through the snowy deodar forest."),
           (43.1, 289.1, "ICE SKATING", "₹1,500 / person", "Skate under string lights at blue hour."),
           (306.1, 552.6, "EXTEND YOUR WEEK", "Contact us", "Looking to extend your ski or snowboard day or your "
                                                         "accommodation? Please contact us for customised arrangements.")]
for _i, (_x, _xr, _t, _p, _d) in enumerate(ADDONS5):
    _b = (686.2 if _i < 2 else 725.2) + D5
    text(5, _x, _b, _t, "b800", 11.8, CREAM, LS["b800"], max_lines=1)
    text(5, 0, _b, _p, "s700", 9.0, GOLD, 0, align="right", xr=_xr)
    text(5, _x, _b + 11.3, _d, "s400", 7.2, MINT, 0, 246.0, 9.7, max_lines=2)
# footer: Next up -> the renamed last chapter (label, arrow and "NEXT UP" move left to fit, as on every page)
rm(5, 433.2, 464.3, 830.2, 6.05); rm(5, 484.3, 566.0, 830.2, 6.05)
remove_art[5].append(pymupdf.Rect(471.0, 824.0, 478.6, 831.5))
label = "THE ACCOMMODATION AND COST"
lw = len(label) * 6.05 * (0.6 + LS["monoF"])
ax = 567.0 - lw - 6.5 - 6.0
text(5, 0, 830.2, label, "mono", 6.05, GOLD, LS["monoF"], align="right", xr=567.0)
shapes[5].append(("tri", ax, hexrgb("#d9993a")))
text(5, 0, 830.2, "NEXT UP", "mono", 6.05, GOLD, LS["monoF"], align="right", xr=ax - 6.5)

# ============ PAGE 6 · The Accommodation and Cost ============
# round 9 (client, 3 Dec 2026): the heading is "The Accommodation and Cost" (was "Accommodation & the Sum")
remove[6].append((27.7, 200.0, 48.0, 56.0)); expect_gone[6].append((80.2, 28.3))
remove[6].append((27.5, 224.5, 123.8 - 0.75 * 53.29, 123.8 + 0.05 * 53.29)); expect_gone[6].append((123.8, 28.3))
remove_art[6].append(pymupdf.Rect(224.5, 105.3, 236.0, 116.7))   # the gold full stop after "& THE SUM"
text(6, 28.3, 80.2, "THE ACCOMMODATION", "b900", 53.29, INK, LS["b900XL"], max_lines=1)
text(6, 28.3, 123.8, "AND COST", "b900", 53.29, INK, LS["b900XL"], max_lines=1)
_end6 = 28.3 + L.width("AND COST", "b900", 53.29, LS["b900XL"]) - LS["b900XL"] * 53.29
shapes[6].append(("circle", (_end6 + 1.7 + 5.25, 111.0), 5.25, hexrgb("#d99a3a")))
rm(6, 28.3, 286.9, 176.2, 10.8); rm(6, 28.3, 177.1, 189.8, 10.8)
# round 7 (client, 3 Dec 2026): the italic lead ("Not included in the Festival Pass: ...") goes; the paragraph
# moves up so it sits centred beside the hotel photo
for b, x1 in ((209.2, 301.8), (219.8, 299.8), (230.2, 295.7), (240.8, 44.3)):
    rm(6, 28.3, x1, b, 7.7)
BODY6_B = 191.0
body_last, _ = text(6, 28.3, BODY6_B,
                    "Grand Mumtaz Resorts Gulmarg is our partner accommodation for the SoulSki festival. It is located "
                    "approximately 850 metres from the Gulmarg Gondola and 800 metres from the slopes where you’ll be "
                    "training every day. Guests get 6 Nights of accommodation with Breakfast and Dinner meals every day. "
                    "All Wellness activities and Après Ski nights will happen at our partner accommodation only.",
                    "s400", 7.7, INK, 0, 278.0, 10.5, justify=True)   # justified (client, round 9)
assert body_last < 284, body_last

# round 9 (client, 3 Dec 2026): the room photos come first, then the prices. The photos sit under the hotel
# section (see ROOM_TOP below); the rooms bar, the four cards and "How to book" move down by D6, unchanged.
ROOM_LABEL_B, ROOM_TOP = 304.0, 312.0
ROOM_SLOTS = [(0.0, 0.0, 165.0, 104.0), (173.0, 0.0, 87.25, 48.0), (173.0, 56.0, 87.25, 48.0)]  # x, y, w, h (visible)
BAR6 = ROOM_TOP + 104.0 + 12.0          # rooms bar top (was 291.0)
D6 = BAR6 - 291.0
remove[6].append((27.5, 567.5, 298.0, 334.5))            # rooms bar: label, room names, prices, captions
remove_art[6].append(pymupdf.Rect(28.0, 290.5, 567.5, 341.7))
_BAR_DIV = (0.07840000092983246, 0.13330000638961792, 0.10980000346899033)
shapes[6] += [("rect", pymupdf.Rect(28.5, BAR6, 567.0, BAR6 + 50.2), (0.89410001039505, 0.9136999845504761, 0.8823999762535095), 1.0),
              ("rect", pymupdf.Rect(28.5, BAR6, 171.0, BAR6 + 50.2), (0.0706000030040741, 0.14900000393390656, 0.12160000205039978), 1.0),
              ("rect", pymupdf.Rect(171.0, BAR6, 171.8, BAR6 + 50.2), _BAR_DIV, 0.1412000060081482),
              ("rect", pymupdf.Rect(369.0, BAR6, 369.8, BAR6 + 50.2), _BAR_DIV, 0.1412000060081482)]
text(6, 39.7, 318.0 + D6, "ROOMS · PER ROOM, PER NIGHT", "mono", 6.0, CREAM, 0.14)
for _x, _n, _pr, _cap in ((184.4, "PREMIUM ROOM", "₹14,000", "6 nights · ₹84,000 a room"),
                          (382.4, "PREMIUM EXECUTIVE ROOM", "₹16,500", "Bigger, with a bathtub · 6 nights · ₹99,000 a room")):
    text(6, _x, 308.2 + D6, _n, "b800", 10.99, INK2, LS["b800"])
    text(6, _x, 322.5 + D6, _pr, "s700", 11.5, INK)
    text(6, _x, 331.5 + D6, _cap, "s400", 6.49, GREY)
# the sum: every pass + room combination, per person, as 2 x 2 cards (same card, notch, rules and type as before)
remove[6].append((27.5, 567.5, 362.0, 462.0))
remove_art[6].append(pymupdf.Rect(28.0, 352.0, 567.5, 540.0))
CARD = (0.0706000030040741, 0.14900000393390656, 0.12160000205039978)
THIN, GOLDR = hexrgb(MINT), hexrgb("#d99a3a")
PASS = "₹63,500"
SUMS = [
    ("PREMIUM ROOM · TWIN SHARING · PER PERSON", "SHARING A ROOM", "Premium Room, your half of 6 nights", "₹42,000", "₹1,05,500"),
    ("PREMIUM ROOM · SINGLE · PER PERSON", "ROOM TO YOURSELF", "Premium Room, 6 nights", "₹84,000", "₹1,47,500"),
    ("PREMIUM EXECUTIVE ROOM · TWIN SHARING · PER PERSON", "SHARING A ROOM", "Premium Executive Room, your half of 6 nights", "₹49,500", "₹1,13,000"),
    ("PREMIUM EXECUTIVE ROOM · SINGLE · PER PERSON", "ROOM TO YOURSELF", "Premium Executive Room, 6 nights", "₹99,000", "₹1,62,500"),
]
COLS, ROWS, NOTCH = ((28.5, 293.25), (301.75, 567.0)), ((352.5 + D6, 441.6 + D6), (450.1 + D6, 539.25 + D6)), 9.75
for n, (eyebrow, title, room, room_amt, total) in enumerate(SUMS):
    (x0, x1), (y0, y1) = COLS[n % 2], ROWS[n // 2]
    shapes[6].append(("poly", [(x0, y0), (x1 - NOTCH, y0), (x1, y0 + NOTCH), (x1, y1), (x0, y1)], CARD, 1.0))
    lx, rx = x0 + 11.25, x1 - 11.6
    text(6, lx, y0 + 14.5, eyebrow, "mono", 5.7, GOLD, 0.12)
    text(6, lx, y0 + 29.0, title, "b900", 13.2, CREAM, LS["b900"])
    # round 7 (client, 3 Dec 2026): "× 1" makes clear each combination is one Festival Pass at the single-pass price
    for j, (label, amt) in enumerate((("Festival Pass × 1", PASS), (room, room_amt))):
        b = y0 + 42.5 + j * 12.0
        text(6, lx, b, label, "s400", 7.15, MINT2)
        text(6, 0, b, amt, "s400", 7.15, MINT2, align="right", xr=rx)
        rule(6, lx, x1 - 12.0, b + 3.7, THIN, 0.1804)
    rule(6, lx, x1 - 12.0, y0 + 63.0, GOLDR, 1.0)
    text(6, lx, y0 + 77.0, "You pay", "s600", 9.19, CREAM)
    text(6, 0, y0 + 77.0, total, "s700", 10.99, GOLD, align="right", xr=rx)

# how to book (moved down by D6 with the prices; same type as the original)
remove[6].append((27.5, 567.5, 548.0, 602.0))
text(6, 28.3, 561.0 + D6, "HOW TO", "b900", 13.0, INK2, LS["b900"])
text(6, 28.3, 572.2 + D6, "BOOK", "b900", 13.0, INK2, LS["b900"])
for _x, _n, _t, _s in ((88.4, "01", "BUILD YOUR WEEK", "Pick your pass, select the number of guests, and any activities you want."),
                       (250.9, "02", "SIGN IN WITH YOUR EMAIL", "We send a 6-digit code. No password to remember."),
                       (413.5, "03", "PAY AND PACK", "Pay the booking amount now, by UPI or bank transfer. Remaining balance due "
                                                     "30 days before the festival.")):
    text(6, _x, 556.5 + D6, _n, "mono", 6.0, GOLD, 0.15)
    text(6, _x, 570.0 + D6, _t, "b800", 10.99, INK2, LS["b800"])
    HOWTO_END, _ = text(6, _x, 580.5 + D6, _s, "s400", 7.0, INK, 0, 150.0, 9.35, max_lines=3)
assert HOWTO_END + 6 < 752.2, HOWTO_END   # clear of the footer rule
# round 6 (client, 3 Dec 2026): the "Confirm dates, rates and the partner accommodation when you book." line goes
rm(6, 28.3, 191.4, 804.8, 6.2)

# round 9 (client, 3 Dec 2026): the Social Ski Club logo goes from the logo row (removed from the content stream
# below) and two gold torn-paper buttons take its place, dead straight like round 8's: "Click to book now" and
# "Click to read our terms and conditions" (moved up from the bottom footer row). Both are clickable links
# (added after the overlay is stamped, see LINKS below).
SITE = "https://socialskiclub.com"
LINKS = {p: [] for p in range(1, 7)}
import photos  # noqa: E402

BTN_H, BTN_CY, BTN_SIZE, BTN_LS = 28.0, 777.4, 12.0, 0.02   # logo row: logo was 762-792.8, contacts 767-800
BTN_PAD, BTN_GAP = 13.0, 10.0
# round 10 (client, 4 Dec 2026): the row holds only the two buttons, Book Now at the far left and Terms at the far
# right; the website, email and Instagram lines go from this row
rm(6, 496.6, 566.9, 774.0, 8.4); rm(6, 461.7, 566.9, 785.2, 8.4)
for _lab, _uri, _seed, _side in (("CLICK HERE TO BOOK NOW  →", SITE + "/book/", 11, "left"),
                                 ("CLICK HERE TO READ OUR TERMS & CONDITIONS", SITE + "/#terms", 7, "right")):
    _w = L.width(_lab, "b900", BTN_SIZE, BTN_LS) - BTN_LS * BTN_SIZE + 2 * BTN_PAD
    _bx = 28.5 if _side == "left" else 567.0 - _w
    _by = BTN_CY - BTN_H / 2
    _png = WORK / f"btn-{_seed}.png"
    _bw, _bh, _ox, _oy = photos.torn_paper(_w, BTN_H, hexrgb(GOLD), _png, seed=_seed, straight=True)
    html[6].append(f'<img src="{_png.resolve().as_uri()}" style="position:absolute;left:{_bx - _ox:.3f}pt;'
                   f'top:{_by - _oy:.3f}pt;width:{_bw:.3f}pt;height:{_bh:.3f}pt">')
    text(6, _bx + BTN_PAD, BTN_CY + 0.354 * BTN_SIZE, _lab, "b900", BTN_SIZE, INK2, BTN_LS, max_lines=1)
    LINKS[6].append((pymupdf.Rect(_bx, _by, _bx + _w, _by + BTN_H), _uri))
    if _side == "left":
        _left_end = _bx + _w
    else:
        assert _bx - _left_end > 20.0, (_left_end, _bx)   # a clear gap between the two buttons

# ================= apply =================
def lines_of(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            if t:
                out.append((round(l["spans"][0]["origin"][1], 1), round(l["bbox"][0], 1), t))
    return out


doc = pymupdf.open(SRC)
# cover: the skier (with its snow patch) and the Social Ski Club logo move to the centre line.
# Stream units are 0.24pt with y running down; a "s 0 0 s tx ty cm" in front of each image's own matrix moves it.
_U = 0.24
_xr = doc[0].get_contents()[0]
_st = doc.xref_stream(_xr)
def _t(s_, tx, ty):
    return f"{s_} 0 0 {s_} {tx / _U:.4f} {ty / _U:.4f} cm\n".encode()
for _m, _T in ((b"1372.3595 67.119576 42.84124 -875.95294 1184.25671 1889.3396 cm", _t(SKIER_S, *SKIER_T)),
               (b"1848.0436 -210.55797 -198.67163 -1743.7185 859.50586 2202.9814 cm", _t(SKIER_S, *SKIER_T)),
               (b"496.87497 0 0 -112.5 187.5 300 cm", _t(LOGO_S, *LOGO_T))):
    assert _st.count(_m) == 1, _m
    _st = _st.replace(_m, _T + _m)
doc.update_stream(_xr, _st)

# p3 (round 5, client, 3 Dec 2026): the tall torn photo frame ran off the right of the page. It now leans half as
# much (2.4 -> 1.2 degrees), its visible left edge sits just right of the day list and its top-right corner stays
# on the page; it is narrowed (not shortened) to fit, and holds all seven day photos, one under another.
import math  # noqa: E402

import numpy as np  # noqa: E402

import photos  # noqa: E402

P3_FRAME = 56
_OLD3 = (1070.06042, 44.84882, 120.266861, -2869.4805, 1426.50635, 3070.3494)
_xr3 = doc[2].get_contents()[0]
_st3 = doc.xref_stream(_xr3)
_old3 = b"1070.06042 44.84882 120.266861 -2869.4805 1426.50635 3070.3494 cm"
assert _st3.count(_old3) == 1
_m3 = np.asarray(photos._template(doc, P3_FRAME)[1]) >= 250
_ys3, _xs3 = np.nonzero(_m3)
_h3, _w3 = _m3.shape
UC0, UC1 = _xs3.min() / _w3, (_xs3.max() + 1) / _w3            # visible part, in the image's unit square
VC0, VC1 = 1 - (_ys3.max() + 1) / _h3, 1 - _ys3.min() / _h3     # (v = 0 is the bottom)
W3 = math.hypot(_OLD3[0], _OLD3[1]) * _U
H3 = math.hypot(_OLD3[2], _OLD3[3]) * _U
CY3 = _OLD3[5] * _U + 0.5 * _OLD3[1] * _U + 0.5 * _OLD3[3] * _U  # keep the frame's vertical centre
TH3 = math.radians(1.2)
LEFT3, RIGHT3 = 355.0, 576.0   # visible frame: bottom-left corner x, top-right corner x
W3N = ((RIGHT3 - LEFT3) - (VC1 - VC0) * H3 * math.sin(TH3)) / ((UC1 - UC0) * math.cos(TH3))
_wv = (W3N * math.cos(TH3), W3N * math.sin(TH3))
_hv = (H3 * math.sin(TH3), -H3 * math.cos(TH3))
_ox = LEFT3 - UC0 * _wv[0] - VC0 * _hv[0]
_oy = CY3 - 0.5 * _wv[1] - 0.5 * _hv[1]
_new3 = " ".join(f"{v / _U:.4f}" for v in (*_wv, *_hv, _ox, _oy)).encode() + b" cm"
doc.update_stream(_xr3, _st3.replace(_old3, _new3))
P3_SX = W3N / W3
P3_O, P3_WV, P3_HV = (_ox, _oy), _wv, _hv
print(f"p3 frame: width {W3:.1f} -> {W3N:.1f} pt, visible x {LEFT3}-{RIGHT3}")

# p6 (round 9, client, 3 Dec 2026): the Grand Mumtaz photo leans less (1.8 -> 0.6 degrees, turned about its
# centre), and the Social Ski Club logo in the footer goes
HOTEL_TILT_NEW = 0.6
_xr6 = doc[5].get_contents()[0]
_st6 = doc.xref_stream(_xr6)
_old6 = b"1107.45325 -34.803123 -21.547783 -685.6615 1326.52905 1236.15405 cm"
assert _st6.count(_old6) == 1 and _st6.count(b"/X116 Do") == 1
_a6, _b6, _e6 = (1107.45325, -34.803123), (-21.547783, -685.6615), (1326.52905, 1236.15405)
_c6 = (_e6[0] + _a6[0] / 2 + _b6[0] / 2, _e6[1] + _a6[1] / 2 + _b6[1] / 2)
_d6 = math.atan2(-_a6[1], _a6[0]) - math.radians(HOTEL_TILT_NEW)   # y runs down: turn clockwise by this much
def _rot6(v):
    return (v[0] * math.cos(_d6) - v[1] * math.sin(_d6), v[0] * math.sin(_d6) + v[1] * math.cos(_d6))
_a6n, _b6n = _rot6(_a6), _rot6(_b6)
_e6n = (_c6[0] - _a6n[0] / 2 - _b6n[0] / 2, _c6[1] - _a6n[1] / 2 - _b6n[1] / 2)
_new6 = " ".join(f"{v:.4f}" for v in (*_a6n, *_b6n, *_e6n)).encode() + b" cm"
doc.update_stream(_xr6, _st6.replace(_old6, _new6).replace(b"/X116 Do", b""))

# where the photos that get a label sit (read now: swapping a photo later gives it a new xref)
TAGGED = [(2, 49), (4, 76), (5, 96), (5, 98), (6, 124)]
PHOTO_GEOM = {}
for _pn, _xr in TAGGED:
    _info = next(i for i in doc[_pn - 1].get_image_info(xrefs=True) if i["xref"] == _xr)
    _m = np.asarray(photos._template(doc, _xr)[1]) >= 250
    _ys, _xs = np.nonzero(_m)
    PHOTO_GEOM[(_pn, _xr)] = (_info["transform"], _xs.min() / _m.shape[1], (_ys.max() + 1) / _m.shape[0])

before = [lines_of(p) for p in doc]
for i, page in enumerate(doc, start=1):
    for x0, x1, y0, y1 in remove[i]:
        page.add_redact_annot(pymupdf.Rect(x0, y0, x1, y1), fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                          text=pymupdf.PDF_REDACT_TEXT_REMOVE)
    if remove_art[i]:
        for r in remove_art[i]:
            page.add_redact_annot(r, fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=pymupdf.PDF_REDACT_TEXT_NONE)

# report exactly which original lines were removed
for i, page in enumerate(doc, start=1):
    after = set(lines_of(page))
    gone = [l for l in before[i - 1] if l not in after]
    print(f"--- page {i}: {len(gone)} original lines removed")
    for g in gone:
        print("   ", g)

# the club's own photographs replace the stock ones, printed in the same dot screen with the same torn edges
IMG = pathlib.Path(FONTDIR).resolve().parents[2] / "static" / "img"

# p6 (round 5, client, 3 Dec 2026): the Premium Room and Premium Executive Room photos (the website's room
# galleries), each as a torn-edge photo with a drop shadow like the guide's other photos. Edges and shadows are
# taken from the guide's own photos (read here, before those are swapped). Two groups in the free band above
# the footer: a large bedroom and two smaller photos beside it.
ROOMS = [
    ("PREMIUM ROOM", 28.5, [("premium-0-bedroom.webp", 98, dict(fx=0.55), -0.9),
                            ("premium-2-wardrobe.webp", 124, dict(fx=0.45), 1.1),
                            ("premium-1-bathroom.webp", 76, dict(fy=0.55), -0.6)]),
    ("PREMIUM EXECUTIVE ROOM", 306.75, [("executive-1-bedroom.webp", 124, dict(fx=0.5), 0.8),
                                        ("executive-2-bedroom.webp", 98, dict(fx=0.5), -1.0),
                                        ("executive-4-bathtub.webp", 76, dict(fy=0.55), 1.2)]),
]
for g, (label, gx, shots) in enumerate(ROOMS):
    text(6, gx, ROOM_LABEL_B, label, "mono", 6.4, GOLD, LS["monoE"])
    for k, ((fname, tx, kw, deg), (sx_, sy_, vw, vh)) in enumerate(zip(shots, ROOM_SLOTS)):
        png = WORK / f"room-{g}{k}.png"
        bw, bh, ox, oy = photos.torn(doc, tx, str(IMG / "stay" / "rooms" / fname), vw, vh, png, **kw)
        html[6].append(
            f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{gx + sx_ - ox:.3f}pt;'
            f'top:{ROOM_TOP + sy_ - oy:.3f}pt;width:{bw:.3f}pt;height:{bh:.3f}pt;'
            f'transform-origin:{ox + vw / 2:.3f}pt {oy + vh / 2:.3f}pt;transform:rotate({deg}deg)">')

# p5 (round 9, client, 3 Dec 2026): the website's Sound Meditation and Spa & Massage photos under Wellness,
# torn-edge like the room photos
for _k, (_f, _cap, _tx, _kw, _deg) in enumerate(WELL_PHOTOS):
    _x = 238.1 + _k * (WELL_PH_W + WELL_GAP)
    png = WORK / f"well-{_k}.png"
    bw, bh, ox, oy = photos.torn(doc, _tx, str(IMG / "photos" / _f), WELL_PH_W, WELL_PH_H, png, **_kw)
    html[5].append(
        f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{_x - ox:.3f}pt;'
        f'top:{WELL_PH_TOP - oy:.3f}pt;width:{bw:.3f}pt;height:{bh:.3f}pt;'
        f'transform-origin:{ox + WELL_PH_W / 2:.3f}pt {oy + WELL_PH_H / 2:.3f}pt;transform:rotate({_deg}deg)">')

# p5 (round 11): the add-on photos, torn-edge like the guide's other photos, on the dark panel
for _k, (_f, _tx, _kw, _deg) in enumerate(ADDON_PHOTOS):
    _x = PH5_X0 + _k * (PH5_W + PH5_GAP)
    png = WORK / f"addon-{_k}.png"
    bw, bh, ox, oy = photos.torn(doc, _tx, str(IMG / "photos" / _f), PH5_W, PH5_H, png, **_kw)
    html[5].append(
        f'<img src="{png.resolve().as_uri()}" style="position:absolute;left:{_x - ox:.3f}pt;'
        f'top:{PH5_TOP - oy:.3f}pt;width:{bw:.3f}pt;height:{bh:.3f}pt;'
        f'transform-origin:{ox + PH5_W / 2:.3f}pt {oy + PH5_H / 2:.3f}pt;transform:rotate({_deg}deg)">')

# p3: the seven day photos (Week 1 order, as listed on the page), one under another in the tall frame
# round 12 (client, 6 Dec 2026): only the photos the website uses now for each day (its ItineraryDay images; wide
# versions of the same shots); the older day-first-tracks / day-wellness / day-kashmiri-apres / day-grand-apres go
DAY_PHOTOS = [("day-arrival.jpg", dict(fy=0.55)), ("c-skiing-wide.webp", dict(fy=0.62)),
              ("c-snowyoga-wide.webp", dict(fy=0.62)), ("day-mountain-tribe.jpg", dict(fy=0.4)),
              ("c-sufi-wide.webp", dict(fy=0.5)), ("c-apres-wide-2.webp", dict(fy=0.5)),
              ("day-farewell.jpg", dict(fy=0.42))]
DAY_STRIPS = photos.stack(doc, 3, P3_FRAME, [(str(IMG / "photos" / f), kw) for f, kw in DAY_PHOTOS], sx=P3_SX, gutter_pt=3.5, pt_w=W3)

for pno, xref, src, kw in [
    (2, 49, "photos/day-first-tracks.jpg", dict(fx=0.55, fy=0.5)),
    (4, 76, "photos/c-apres-wide.webp", dict(fx=0.5, fy=0.42)),  # the website's Grand Après Ski Party photo
    (5, 96, "photos/c-snowyoga-tall.webp", dict(fx=0.5, fy=0.7, zoom=1.12)),
    (5, 98, "photos/c-wazwan-wide.webp", dict(fx=0.5, fy=0.5)),
    (6, 124, "stay/grand-mumtaz-exterior-2.webp", dict(fx=0.5, fy=0.6, zoom=1.15)),
]:
    photos.colour(doc, pno, xref, str(IMG / src), **kw)  # in colour (client, 3 Dec 2026)

# round 12 (client, 6 Dec 2026): every photo without a label gets one: a small pine tag with gold capitals, set
# on the photo's lower-left corner and turned with the photo
TAG_SIZE, TAG_LS, TAG_PAD, TAG_H = 5.6, 0.16, 5.0, 12.0


def photo_tag(p, x, y, deg, label, dx=7.0, dy=7.0):
    """Tag whose box starts dx right of and dy above the corner (x, y) of a photo turned by deg."""
    tw = L.width(label, "mono6", TAG_SIZE, TAG_LS) - TAG_LS * TAG_SIZE
    top = -dy - TAG_H
    tb = top + TAG_H / 2 + 0.36 * TAG_SIZE - L.k["mono6"] * TAG_SIZE   # caps centred in the box
    html[p].append(
        f'<div style="position:absolute;left:{x:.3f}pt;top:{y:.3f}pt;transform-origin:0 0;transform:rotate({deg:.3f}deg)">'
        f'<div style="position:absolute;left:{dx}pt;top:{top:.3f}pt;width:{tw + 2 * TAG_PAD:.3f}pt;height:{TAG_H}pt;'
        f'background:{INK2};opacity:0.92"></div>'
        f'<div class="l" style="left:{dx + TAG_PAD}pt;top:{tb:.3f}pt;font-size:{TAG_SIZE}pt;letter-spacing:{TAG_LS}em">'
        f'<span style="font-family:mono6;color:{GOLD}">{label}</span></div></div>')


def tag_pdf_photo(pno, xref, label):
    """Label one of the PDF's own torn photos: its lower-left visible corner, from the image's matrix and mask."""
    (a, b, c, d_, e, f), u, t = PHOTO_GEOM[(pno, xref)]   # (u, t) -> (e + u a + t c, f + u b + t d); t = 0 at the top
    photo_tag(pno, e + u * a + t * c, f + u * b + t * d_, math.degrees(math.atan2(b, a)), label)


def tag_overlay_photo(pno, x, y, w, h, deg, label):
    """Label a torn photo placed in the overlay (visible box x, y, w, h turned by deg about its centre)."""
    r = math.radians(deg)
    cx, cy, vx, vy = x + w / 2, y + h / 2, -w / 2, h / 2
    photo_tag(pno, cx + vx * math.cos(r) - vy * math.sin(r), cy + vx * math.sin(r) + vy * math.cos(r), deg, label)


tag_pdf_photo(2, 49, "SKIING & SNOWBOARDING")
tag_pdf_photo(4, 76, "THE GRAND APRÈS SKI PARTY")
tag_pdf_photo(5, 96, "SNOW YOGA")
tag_pdf_photo(5, 98, "KASHMIRI WAZWAN DINNER")
tag_pdf_photo(6, 124, "GRAND MUMTAZ RESORTS GULMARG")
for _k, _lab in enumerate(("SNOWMOBILE RIDE", "ATV RIDE", "ICE SKATING")):
    tag_overlay_photo(5, PH5_X0 + _k * (PH5_W + PH5_GAP), PH5_TOP, PH5_W, PH5_H, ADDON_PHOTOS[_k][3], _lab)
# round 14 (client, 6 Dec 2026): Sound Meditation and Spa & Massage get the same pine tag on the photo
# (they were gold captions under the photos)
for _k, (_f, _cap, _tx, _kw, _deg) in enumerate(WELL_PHOTOS):
    tag_overlay_photo(5, 238.1 + _k * (WELL_PH_W + WELL_GAP), WELL_PH_TOP, WELL_PH_W, WELL_PH_H, _deg, _cap)
# p3: the day strips carry no tags (client, 6 Dec 2026, round 13)

ov = L.render([("".join(html[i])) for i in range(1, 7)], WORK / "overlay.pdf")
for i, page in enumerate(doc, start=1):
    for sh in shapes[i]:
        s = page.new_shape()
        if sh[0] == "rect":
            s.draw_rect(sh[1]); s.finish(color=None, fill=sh[2], fill_opacity=sh[3], width=0)
        elif sh[0] == "circle":
            s.draw_circle(sh[1], sh[2]); s.finish(color=None, fill=sh[3], width=0)
        elif sh[0] == "poly":
            s.draw_polyline(sh[1]); s.finish(color=None, fill=sh[2], fill_opacity=sh[3], closePath=True, width=0)
        else:
            x = sh[1]
            s.draw_polyline([(x, 824.716), (x, 830.716), (x + 6, 827.716)]); s.finish(color=None, fill=sh[2], closePath=True, width=0)
        s.commit()
    o = ov[i - 1]
    page.show_pdf_page(pymupdf.Rect(0, 0, o.rect.width, o.rect.height), ov, i - 1, overlay=True)
    for r, uri in LINKS[i]:
        page.insert_link({"kind": pymupdf.LINK_URI, "from": r, "uri": uri})
# the colour photos are stored as JPEG (q88) so the file stays small; masks and the logo stay lossless
import io  # noqa: E402
from PIL import Image  # noqa: E402
_seen = set()
for _p in doc:
    if _p.number == 0:
        continue
    for (_xr, _sm, _w, _h, *_r) in _p.get_images(full=True):
        if not _sm or _xr in _seen or _w < 800:
            continue
        _seen.add(_xr)
        _px = pymupdf.Pixmap(doc, _xr)
        _buf = io.BytesIO()
        Image.frombytes("RGB", (_px.width, _px.height), _px.samples).save(_buf, "JPEG", quality=88, subsampling=0)
        doc.update_stream(_xr, _buf.getvalue(), compress=False)
        doc.xref_set_key(_xr, "Filter", "/DCTDecode"); doc.xref_set_key(_xr, "DecodeParms", "null")
        doc.xref_set_key(_xr, "ColorSpace", "/DeviceRGB")
doc.set_metadata({**doc.metadata, "modDate": pymupdf.get_pdf_now()})
doc.save(OUT, garbage=3, deflate=True)
print("week 2 note ends at", round(WEEK2_END, 1), "| please note ends at", round(_nl, 1), "| day list ends at", round(DAY_LIST_END, 1), "| overlay page size", ov[0].rect)
print("saved", OUT)
