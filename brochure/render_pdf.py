"""Render the SOULSKI Festival Pass Guide HTML to an A4 PDF (and optional PNG previews).

Usage:
    python render_pdf.py            # writes SOULSKI_2027_Festival_Pass_Guide.pdf next to this file
    python render_pdf.py --png DIR  # also writes one PNG per page into DIR

Needs: pip install playwright  (uses any installed Chromium; set CHROME_PATH to point at one)
"""
import os
import pathlib
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "soulski-pass-guide.html"
OUT = HERE / "SOULSKI_2027_Festival_Pass_Guide.pdf"


def main():
    png_dir = None
    if "--png" in sys.argv:
        png_dir = pathlib.Path(sys.argv[sys.argv.index("--png") + 1])
        png_dir.mkdir(parents=True, exist_ok=True)
    exe = os.environ.get("CHROME_PATH") or None
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=exe)
        page = browser.new_page(viewport={"width": 794, "height": 1123}, device_scale_factor=2)
        page.goto(SRC.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(800)
        page.emulate_media(media="print")
        page.pdf(path=str(OUT), format="A4", print_background=True, prefer_css_page_size=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
        print("PDF:", OUT)
        if png_dir:
            for i, el in enumerate(page.query_selector_all("section.page"), 1):
                el.screenshot(path=str(png_dir / f"page{i:02d}.png"))
            print("PNGs:", png_dir)
        browser.close()


if __name__ == "__main__":
    main()
