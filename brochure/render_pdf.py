"""Build the SOULSKI Festival Pass Guide PDF from the website's own content.

Step 1 runs `manage.py build_pass_guide` (writes soulski-pass-guide.html from the site data),
step 2 prints that HTML to an A4 PDF with clickable contents links and PDF bookmarks.

Usage:
    python render_pdf.py                 # writes SOULSKI_2027_Festival_Pass_Guide.pdf next to this file
    python render_pdf.py --skip-build    # print the existing HTML only
    python render_pdf.py --png DIR       # also save one PNG per page into DIR
    python render_pdf.py --design v2     # v2 = printed itinerary, v3 = premium festival poster (default v1 = website look)

Needs: pip install playwright  (uses any installed Chromium; set CHROME_PATH to point at one).
SITE_URL in the project's .env (or --site URL) sets where the Book now links go.
"""
import json
import os
import pathlib
import subprocess
import sys

from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent
# design -> (HTML written by build_pass_guide, PDF, bookmarks file)
DESIGNS = {
    "v1": ("soulski-pass-guide.html", "SOULSKI_2027_Festival_Pass_Guide.pdf", "toc.json"),
    "v2": ("soulski-pass-guide-v2.html", "SOULSKI_2027_Festival_Pass_Guide_v2.pdf", "toc-v2.json"),
    "v3": ("soulski-pass-guide-v3.html", "SOULSKI_2027_Festival_Pass_Guide_v3.pdf", "toc-v3.json"),
}
DESIGN = sys.argv[sys.argv.index("--design") + 1] if "--design" in sys.argv else "v1"
SRC, OUT, TOC = HERE / DESIGNS[DESIGN][0], HERE / DESIGNS[DESIGN][1], HERE / "assets" / DESIGNS[DESIGN][2]


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def add_bookmarks():
    """Write the contents page's entries into the PDF's bookmark panel (needs pymupdf; skipped without it)."""
    toc_file = TOC
    try:
        import pymupdf
    except ImportError:
        print("pymupdf not installed: PDF saved without bookmarks")
        return
    if not toc_file.exists():
        return
    doc = pymupdf.open(OUT)
    doc.set_toc(json.loads(toc_file.read_text(encoding="utf-8")))
    doc.set_metadata({**doc.metadata, "title": "SOULSKI 2027 · Festival Pass Guide", "author": "Social Ski Club"})
    doc.save(str(OUT) + ".tmp", garbage=3, deflate=True)
    doc.close()
    os.replace(str(OUT) + ".tmp", OUT)


def main():
    if "--skip-build" not in sys.argv:
        py = ROOT / ".venv" / "Scripts" / "python.exe"
        if not py.exists():
            py = ROOT / ".venv" / "bin" / "python"
        cmd = [str(py), "manage.py", "build_pass_guide", "--design", DESIGN] + (["--site", arg("--site")] if arg("--site") else [])
        subprocess.run(cmd, cwd=ROOT, check=True)

    png_dir = pathlib.Path(arg("--png")) if arg("--png") else None
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME_PATH") or None)
        page = browser.new_page(viewport={"width": 794, "height": 1123}, device_scale_factor=2)
        page.goto(SRC.as_uri(), wait_until="networkidle")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(600)
        page.emulate_media(media="print")
        page.pdf(path=str(OUT), format="A4", print_background=True, prefer_css_page_size=True,
                 margin={"top": "0", "right": "0", "bottom": "0", "left": "0"}, tagged=True)
        add_bookmarks()
        print("PDF:", OUT)
        if png_dir:
            png_dir.mkdir(parents=True, exist_ok=True)
            for i, el in enumerate(page.query_selector_all("section.page"), 1):
                el.screenshot(path=str(png_dir / f"page{i:02d}.png"))
            print("PNGs:", png_dir)
        browser.close()


if __name__ == "__main__":
    main()
