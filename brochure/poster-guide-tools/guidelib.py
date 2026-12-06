"""Edit text in the SOULSKI guide PDF without touching its design.

Old text is removed with text-only redactions (images, shapes and backgrounds stay as they are);
new text is typeset by Chromium (same engine that made the original) on a transparent overlay
and stamped onto the page at the same coordinates (PDF points, origin top-left, y = baseline)."""
import html
import pathlib
import re

import pymupdf
from playwright.sync_api import sync_playwright

PAGE_W, PAGE_H = 594.96, 841.92

FONT_FILES = {
    "mono": "SoulskiMono-500.ttf",
    "mono6": "SoulskiMono-600.ttf",
    "b500": "BarlowCondensed-Medium.ttf",
    "b800": "BarlowCondensed-ExtraBold.ttf",
    "b900": "BarlowCondensed-Black.ttf",
    "s400": "SoulskiSans-400.ttf",
    "s500": "SoulskiSans-500.ttf",
    "s600": "SoulskiSans-600.ttf",
    "s700": "SoulskiSans-700.ttf",
    "i400d": "SoulskiSerifDisplay-400i.ttf",
    "i300d": "SoulskiSerifDisplay-300i.ttf",
    "i400": "SoulskiSerif-400i.ttf",
}
# Newsreader italic as the website loads it (Google Fonts variable font, optical size follows the font size),
# measured in Python with the closest static cut.
WEB = {"nw300": ("SoulskiSerifDisplay-400i.ttf", 300), "nw400": ("SoulskiSerifDisplay-400i.ttf", 400),
       "nw500": ("SoulskiSerifDisplay-400i.ttf", 500)}
GOOGLE = "https://fonts.googleapis.com/css2?family=Newsreader:ital,opsz,wght@1,6..72,300..600&display=block"


class Lib:
    def __init__(self, fontdir):
        self.fontdir = pathlib.Path(fontdir).resolve()
        self.fonts = {k: pymupdf.Font(fontfile=str(self.fontdir / f)) for k, f in FONT_FILES.items()}
        self.fonts.update({k: pymupdf.Font(fontfile=str(self.fontdir / f)) for k, (f, w) in WEB.items()})
        self.k = {}  # baseline offset / font-size, measured in Chromium

    # ---------- measuring and wrapping ----------
    def width(self, text, font, size, ls):
        if font.endswith("^"):
            return self.width(text, font[:-1], size * 0.62, ls)
        return self.fonts[font].text_length(text, fontsize=size) + ls * size * len(text)

    def runs(self, text, font, color, bfont=None, bcolor=None):
        """'**bold**' segments switch to bfont/bcolor."""
        out = []
        for i, seg in enumerate(text.split("**")):
            f, c = (bfont, bcolor or color) if i % 2 else (font, color)
            for j, sub in enumerate(seg.split("^^")):  # '^^st^^' = superscript
                if sub:
                    out.append((sub, f + "^" if j % 2 else f, c))
        return out

    def wrap(self, runs, size, ls, width):
        """Greedy word wrap over styled runs -> list of lines (each a list of runs). '\n' forces a break."""
        words = []  # (text, font, color, glue_before)
        for text, font, color in runs:
            for j, part in enumerate(re.split(r"([ \n]+)", text)):
                if not part:
                    continue
                if not part.strip(" \n"):
                    words.append((" " if "\n" not in part else "\n", font, color, True))
                else:
                    words.append((part, font, color, False))
        lines, cur, curw, pend = [], [], 0.0, None
        for w, font, color, space in words:
            if space:
                if w == "\n":
                    lines.append(cur); cur, curw, pend = [], 0.0, None
                else:
                    pend = (font, color)
                continue
            ww = self.width(w, font, size, ls)
            sw = self.width(" ", pend[0], size, ls) if (pend and cur) else 0.0
            if cur and width and curw + sw + ww > width:
                lines.append(cur); cur, curw = [], 0.0; sw = 0.0
            if sw:
                cur.append((" ", pend[0], pend[1])); curw += sw
            cur.append((w, font, color)); curw += ww
            pend = None
        if cur:
            lines.append(cur)
        merged = []
        for ln in lines:
            m = []
            for t, f, c in ln:
                if m and m[-1][1] == f and m[-1][2] == c:
                    m[-1] = (m[-1][0] + t, f, c)
                else:
                    m.append((t, f, c))
            merged.append(m)
        return merged

    # ---------- html ----------
    def css(self):
        faces = "".join(
            f'@font-face{{font-family:"{k}";src:url("{(self.fontdir / f).as_uri()}")}}' for k, f in FONT_FILES.items())
        return (faces + f"@page{{size:{PAGE_W}pt {PAGE_H}pt;margin:0}}*{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}html,body{{margin:0;padding:0;background:transparent}}"
                f".pg{{position:relative;width:{PAGE_W}pt;height:{PAGE_H}pt;overflow:hidden;page-break-after:always}}"
                ".l{position:absolute;white-space:pre;line-height:1;font-kerning:normal;"
                "text-rendering:geometricPrecision;-webkit-font-smoothing:antialiased}")

    @staticmethod
    def fcss(f):
        if f.endswith("^"):
            return Lib.fcss(f[:-1]) + ";position:relative;top:-0.42em;font-size:0.62em"
        if f in WEB:
            return f"font-family:'Newsreader';font-style:italic;font-weight:{WEB[f][1]}"
        return f"font-family:'{f}'"

    def line_html(self, runs, x, base, size, ls, align="left", xr=None, width=None):
        k = self.k.get(runs[0][1].rstrip("^"), 0.8)
        top = base - k * size
        if align == "center":  # centred on the page; nudged by half the trailing letter-spacing so the ink is centred
            pos = f"left:{ls * size / 2:.3f}pt;width:{PAGE_W}pt;text-align:center"
        elif align == "justify":  # one line stretched to the column width (word gaps grow)
            pos = f"left:{x:.3f}pt;width:{width:.3f}pt;white-space:nowrap;text-align:justify;text-align-last:justify"
        else:
            pos = f"right:{PAGE_W - xr:.3f}pt" if align == "right" else f"left:{x:.3f}pt"
        spans = "".join(
            f'<span style="{self.fcss(f)};color:{c}">{html.escape(t)}</span>' for t, f, c in runs)
        return f'<div class="l" style="{pos};top:{top:.3f}pt;font-size:{size}pt;letter-spacing:{ls}em">{spans}</div>'

    def render(self, pages_html, out_pdf):
        doc = f'<!doctype html><meta charset=utf-8><link rel="stylesheet" href="{GOOGLE}"><style>' + self.css() + "</style>" + "".join(
            f'<div class="pg">{h}</div>' for h in pages_html)
        src = pathlib.Path(out_pdf).with_suffix(".html")
        src.write_text(doc, encoding="utf-8")
        with sync_playwright() as p:
            b = p.chromium.launch()
            pg = b.new_page()
            pg.goto(src.as_uri(), wait_until="networkidle")
            pg.evaluate("document.fonts.ready")
            pg.wait_for_timeout(300)
            pg.pdf(path=str(out_pdf), prefer_css_page_size=True, print_background=True)
            b.close()
        return pymupdf.open(out_pdf)

    def calibrate(self, tmpdir):
        """Measure where Chromium puts the baseline of a line-height:1 box, for each font."""
        keys = list(FONT_FILES) + list(WEB)
        self.k = {f: 0.0 for f in keys}
        parts = []
        for i, f in enumerate(keys):
            parts.append(self.line_html([("Hxg", f, "#000")], 20, 80 + i * 45, 30, 0))
        ov = self.render(["".join(parts)], pathlib.Path(tmpdir) / "calib.pdf")
        spans = [s for b in ov[0].get_text("dict")["blocks"] for l in b.get("lines", []) for s in l["spans"]]
        spans.sort(key=lambda s: s["origin"][1])
        for i, f in enumerate(keys):
            self.k[f] = (spans[i]["origin"][1] - (80 + i * 45)) / 30
        return self.k
