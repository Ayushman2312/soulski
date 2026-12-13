"""Build the Festival Pass Guide HTML (brochure/soulski-pass-guide.html) from the website's own data.

The guide follows the home page, section by section and word for word (client, 1 Dec 2026): cover, contents,
SOULSKI highlights, the day-wise plan for each week, Festival Pass, Accommodation, add-ons, booking process,
inclusions & exclusions, terms & conditions, and the reserve / contact page (no countdown).
Nothing is written here: every text comes from the same data and constants the home page uses.

Photos are copied into brochure/assets/img/ at the size they print at, so the PDF stays light.
Then run brochure/render_pdf.py to turn the HTML into the PDF.

    python manage.py build_pass_guide [--site https://soulski.example] [--design v2]

Designs (same content, same order): v1 = website look (templates/brochure/pass_guide.html),
v2 = printed itinerary look (templates/brochure/pass_guide_v2.html),
v3 = premium festival-poster look (templates/brochure/pass_guide_v3.html). Each writes its own HTML and bookmarks file.
"""
import html as html_lib
import json
import re
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string

from catalog.models import Festival, ItineraryDay, LegalPage, Package, Stay
from catalog.views import rooms_with_prices
from core.views import HIGHLIGHTS, MARQUEE, home_addons

OUT_DIR = Path(settings.BASE_DIR) / "brochure"
# design -> (template, output HTML, bookmarks file)
DESIGNS = {
    "v1": ("brochure/pass_guide.html", "soulski-pass-guide.html", "toc.json"),
    "v2": ("brochure/pass_guide_v2.html", "soulski-pass-guide-v2.html", "toc-v2.json"),
    "v3": ("brochure/pass_guide_v3.html", "soulski-pass-guide-v3.html", "toc-v3.json"),
}


class Command(BaseCommand):
    help = "Build brochure/soulski-pass-guide.html from the website data (then run brochure/render_pdf.py)."

    def add_arguments(self, parser):
        parser.add_argument("--site", default="", help="Public site address for the Book now links (defaults to SITE_URL).")
        parser.add_argument("--design", default="v1", choices=list(DESIGNS), help="Which design to build (v1 or v2).")

    def handle(self, *args, **opts):
        fest = Festival.current()
        template, out_name, toc_name = DESIGNS[opts["design"]]
        site = (opts["site"] or settings.SITE_URL or "").rstrip("/")

        days = list(ItineraryDay.objects.all())
        weeks = []
        for n in sorted({d.week for d in days}):
            rows = [d for d in days if d.week == n]
            dates = [d.date for d in rows if d.date]
            weeks.append({"n": n, "start": min(dates, default=None), "end": max(dates, default=None), "days": rows,
                          # the week's après days, shown as feature cards in the v3 design
                          "features": [d for d in rows if "après" in d.title.lower()][:2]})

        packages = list(Package.objects.active())
        wa = re.sub(r"[^\d]", "", fest.whatsapp or "")
        terms = LegalPage.objects.filter(slug="terms").first()

        # Terms run over two pages: split the numbered sections where the text is about half way
        secs = [{**s, "n": i} for i, s in enumerate(terms.sections() if terms else [], 1)]
        size = [len(str(s.get("blocks", ""))) + 200 for s in secs]
        half, cut = sum(size) * 0.53, 0          # the first page also carries the heading
        while cut < len(secs) and sum(size[:cut + 1]) <= half:
            cut += 1
        parts = [p for p in (secs[:cut], secs[cut:]) if p]

        # page numbers, in print order
        page = 3
        pages = {"highlight": page}
        for w in weeks:
            page += 1
            w["page"] = page
        for key in ("packages", "accommodation", "activities", "how"):
            page += 1
            pages[key] = page
        pages["inclusions"] = pages["how"]           # booking process and inclusions share a page
        terms_parts = []
        for p in parts:
            page += 1
            terms_parts.append({"sections": p, "page": page})
        pages["terms"] = terms_parts[0]["page"] if terms_parts else page
        pages["reserve"] = page + 1

        # The contents: the client's section names (small) beside the website's own headings
        from core.templatetags.soulski import frange
        contents = [
            {"id": "highlight", "kind": "Highlights", "title": f"{fest.name} <em>highlights</em>"},
            {"id": f"week-{weeks[0]['n']}" if weeks else "cover", "kind": "Day-wise plan", "title": f"{fest.days} days, one line.",
             "page": weeks[0]["page"] if weeks else 0},
        ]
        for w in weeks:
            contents.append({"id": f"week-{w['n']}", "kind": "", "sub": True, "page": w["page"],
                             "title": f"Week {w['n']}" + (f" · {frange(w['start'], w['end'])}" if w["start"] else "")})
        contents += [
            {"id": "packages", "kind": "Pricing", "title": "Festival Pass"},
            {"id": "accommodation", "kind": "Accommodation", "title": "Accommodation"},
            {"id": "activities", "kind": "Add-ons", "title": "Add what moves you."},
            {"id": "how", "kind": "Booking process", "title": "Three steps, no stress."},
            {"id": "inclusions", "kind": "Inclusions & exclusions", "title": "Inclusions &amp; exclusions."},
            {"id": "terms", "kind": "Terms & conditions", "title": "Terms &amp; conditions."},
            {"id": "reserve", "kind": "Reserve", "title": f"Places for <em>{fest.name}, {fest.start_date:%Y}</em> are limited"},
        ]
        n = 0
        for c in contents:
            c.setdefault("page", pages.get(c["id"], 0))
            if not c.get("sub"):
                n += 1
                c["n"] = f"{n:02d}"

        # PDF bookmarks (render_pdf.py writes them into the PDF): the same entries as the contents page
        plain = lambda t: re.sub(r"\s+", " ", html_lib.unescape(re.sub(r"<[^>]+>", "", str(t)))).strip()
        toc = [[1, f"{fest.name} · {fest.tagline}", 1], [1, "Contents", 2]]
        toc += [[2 if c.get("sub") else 1, plain(c["title"]), c["page"]] for c in contents]
        OUT_DIR.mkdir(exist_ok=True)
        (OUT_DIR / "assets").mkdir(exist_ok=True)
        (OUT_DIR / "assets" / toc_name).write_text(json.dumps(toc, ensure_ascii=False, indent=1), encoding="utf-8")

        ctx = {
            "contents": contents,
            "chapter": {**{c["id"]: c["n"] for c in contents if not c.get("sub")},
                        "plan": contents[1].get("n", "")},       # the day-wise plan's chapter number
            "pages": pages,
            "terms_parts": terms_parts,
            "festival": fest,
            "highlights": HIGHLIGHTS,
            "marquee": MARQUEE,
            "weeks": weeks,
            "packages": packages,
            "stays": Stay.objects.all()[:3],
            "rooms": rooms_with_prices(),
            "addons": home_addons(),
            "terms": terms,
            "site": site,
            # without a public address, "Book now" opens a WhatsApp chat with the team instead
            "book_url": f"{site}/book/" if site else (f"https://wa.me/{wa}" if wa else ""),
            "wa_url": f"https://wa.me/{wa}" if wa else "",
        }
        html = render_to_string(template, ctx)
        html = self.localise_images(html)
        OUT_DIR.mkdir(exist_ok=True)
        out = OUT_DIR / out_name
        out.write_text(html, encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"Wrote {out.relative_to(settings.BASE_DIR)}"
                                             f"{'' if site else '  (no SITE_URL: Book now links open WhatsApp)'}"))

    def localise_images(self, html):
        """Point every /static/ image at a print-sized copy in brochure/assets/img/.
        An image's print size comes from its data-w (and optional data-h) attributes, in CSS px; copies are made
        at twice that, so a photo that fills a tall frame keeps enough pixels after cropping."""
        from PIL import Image

        made = {}

        def fix(m):
            tag = m.group(0)
            src = re.search(r'(?:src|href)="/static/([^"]+)"', tag).group(1)
            w = int((re.search(r'data-w="(\d+)"', tag) or [0, 600])[1])
            h = int((re.search(r'data-h="(\d+)"', tag) or [0, 0])[1])
            key = (src, w, h)
            if key not in made:
                path = finders.find(src)
                if not path:
                    self.stderr.write(f"Missing image: {src}")
                    return tag
                im = Image.open(path)
                stem = Path(src).with_suffix("").as_posix()
                if im.mode in ("P", "RGBA", "LA"):            # logos keep their transparency
                    rel = f"assets/{stem}.png"
                    dest = OUT_DIR / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    im.convert("RGBA").save(dest, optimize=True)
                else:
                    rel = f"assets/{stem}-{w}{f'x{h}' if h else ''}.jpg"
                    dest = OUT_DIR / rel
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    im = im.convert("RGB")
                    need = max(w, round(h * im.width / im.height)) * 2      # width that still covers the frame
                    if im.width > need:
                        im = im.resize((need, round(im.height * need / im.width)), Image.LANCZOS)
                    im.save(dest, "JPEG", quality=72, optimize=True)
                made[key] = rel
            return re.sub(r'((?:src|href)=")/static/[^"]+"', rf'\g<1>{made[key]}"', tag)

        return re.sub(r'<(?:img|image)\b[^>]*(?:src|href)="/static/[^"]+"[^>]*>', fix, html)
