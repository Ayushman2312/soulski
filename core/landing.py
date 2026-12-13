"""SOULSKI landing page, served on its own subdomain (soulski.socialskiclub.com, 9 Dec 2026).

One conversion page: hero (text), explainer video, the pass plan day by day, a booking form that hands the guest to
Book Now on the main site with the week and guests filled in, inclusions / exclusions, FAQs and a closing CTA.

LandingHostMiddleware sends every request for a host in settings.LANDING_HOSTS to soulski/urls_landing.py, so the
main site's URLs never answer on the subdomain: "/" is the landing page and any other path redirects to the main site.
All content comes from the same database as the main site (pass, itinerary, FAQs), so prices and dates never drift.
"""
import json
from pathlib import Path

from django.conf import settings
from django.http import HttpResponse, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from catalog.models import FAQ, Festival, ItineraryDay, Package, RoomType, Stay

# The explainer film: the SOULSKI announcement on YouTube (sent by the user, 10 Dec 2026, youtu.be/lYqaZHxmngk).
#   src    a self-hosted file instead: "landing/video/explainer.mp4" (static path, 16:9, H.264)
#   embed  a YouTube / Vimeo player URL (youtube-nocookie.com: no YouTube cookies until the visitor presses play)
#   poster the 16:9 cover shown before play: a static path, or a full https:// URL
# The YouTube player only loads when the visitor taps play (static/landing/landing.js), so the page stays light.
# With src and embed both empty, the section shows a "coming soon" frame instead of a player.
VIDEO = {
    "src": "",
    "embed": "https://www.youtube-nocookie.com/embed/lYqaZHxmngk",
    "poster": "https://i.ytimg.com/vi_webp/lYqaZHxmngk/maxresdefault.webp",
    "poster_fallback": "https://i.ytimg.com/vi/lYqaZHxmngk/maxresdefault.jpg",
    "watch": "https://www.youtube.com/watch?v=lYqaZHxmngk",
    "title": "SOULSKI · The Himalayan Ski Festival · Announcement",
}


def _asset(path):
    return path if not path or path.startswith(("http://", "https://")) else static(path)


# The questions shown on the landing page, in this order (exact question text from the FAQ table).
FAQ_QUESTIONS = [
    "I've never skied. Can I still come?",
    "Do I need my own ski gear?",
    "Can I come alone?",
    "Where will my accommodation be?",
    "How much does it cost?",
    "How does payment work?",
    "What is the cancellation policy?",
    "How do I get to Gulmarg?",
    "Can non-skiers enjoy SOULSKI?",
    "Is the pass safe for first-timers?",
]


def _book_path():
    # reverse on the main site's URLs: on the landing host the request's own urlconf has no bookings
    return reverse("bookings:builder", urlconf=settings.ROOT_URLCONF)


def is_landing_host(request):
    host = request.get_host().split(":")[0].lower()
    return host in getattr(settings, "LANDING_HOSTS", [])


def main_site(request):
    """Where Book Now and the rest of the site live: SITE_URL, or this host without its "soulski." label (local runs)."""
    if settings.SITE_URL:
        return settings.SITE_URL
    host = request.get_host()
    return f"{request.scheme}://{host.split('.', 1)[1] if host.count('.') else host}"


def landing_origin(request):
    return getattr(settings, "LANDING_URL", "") or f"{request.scheme}://{request.get_host()}"


class LandingHostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if is_landing_host(request):
            request.urlconf = "soulski.urls_landing"
        return self.get_response(request)


def _thumb(image):
    """Small square crop made for this page (static/landing/img/<name>.webp), else the original photo."""
    name = Path(image or "").stem
    path = f"landing/img/{name}.webp"
    return path if (Path(settings.BASE_DIR) / "static" / path).exists() else image


def _weeks():
    days = list(ItineraryDay.objects.all())
    out = []
    for n in sorted({d.week for d in days}):
        rows = [d for d in days if d.week == n]
        for d in rows:
            d.thumb = _thumb(d.image)
        dates = [d.date for d in rows if d.date]
        out.append({"n": n, "days": rows, "start": min(dates, default=None), "end": max(dates, default=None)})
    return out


def _faqs():
    by_q = {f.question: f for f in FAQ.objects.filter(question__in=FAQ_QUESTIONS)}
    return [by_q[q] for q in FAQ_QUESTIONS if q in by_q]


def _site_meta(fest):
    """The main site's home page title and description (core/seo.py), word for word."""
    from core.seo import Facts, _pages
    title, desc, _ = _pages(Facts(fest), {})["core:home"]
    return title, desc


def _schema(request, fest, packages, weeks, faqs, about):
    """JSON-LD: one Event per festival week (with the passes as its offers) and the FAQ page."""
    from core.seo import pass_offer_text, passes_summary
    origin, book = landing_origin(request), main_site(request) + _book_path()
    events = []
    for w in weeks:
        if not (w["start"] and w["end"]):
            continue
        events.append({
            "@type": "Event", "name": f"SOULSKI 2027 · Week {w['n']}",
            "description": " ".join(filter(None, (  # the page's about text promises every extra; the passes differ
                f"SOULSKI is a Himalayan ski festival in Gulmarg, Kashmir, created by Social Ski Club, for "
                f"{fest.batch_size if fest else 25} guests per week. Beginners are welcome.", passes_summary(packages)))),
            "startDate": w["start"].isoformat(), "endDate": w["end"].isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {"@type": "Place", "name": "Gulmarg",
                         "address": {"@type": "PostalAddress", "addressLocality": "Gulmarg", "addressRegion": "Jammu and Kashmir", "addressCountry": "IN"}},
            "image": [origin + static("img/brand/og-social-ski-club.jpg")],
            "organizer": {"@type": "Organization", "name": "Social Ski Club", "url": main_site(request)},
            "offers": [{"@type": "Offer", "name": p.name, "description": pass_offer_text(p), "price": p.price_now, "priceCurrency": "INR",
                        "availability": "https://schema.org/InStock", "url": f"{book}?package={p.slug}&w={w['n']}"} for p in packages],
        })
    graph = events + [{"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}} for f in faqs]}]
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")


@require_GET
def landing(request):
    fest = Festival.current()
    # Platinum, Gold and Silver (client, 13 Dec 2026): all three are on the page; the form starts on the most popular
    packages = list(Package.objects.active())
    pkg = next((p for p in packages if p.is_popular), packages[0] if packages else None)
    weeks, faqs = _weeks(), _faqs()
    site = main_site(request)
    book = site + _book_path()
    title, desc = _site_meta(fest)
    what = FAQ.objects.filter(question="What is SOULSKI?").first()  # the site's own one-paragraph description
    return render(request, "landing/soulski.html", {
        "festival": fest, "pkg": pkg, "weeks": weeks, "faqs": faqs,
        "video": {**VIDEO, "poster": _asset(VIDEO.get("poster")), "poster_fallback": _asset(VIDEO.get("poster_fallback") or VIDEO.get("poster"))},
        "stay": Stay.objects.first(), "room_types": RoomType.objects.all(),
        "site": site, "book": book, "book_pass": f"{book}?package={pkg.slug}" if pkg else book,
        "meta_title": title, "meta_desc": desc,
        "canonical": landing_origin(request) + "/", "schema": _schema(request, fest, packages, weeks, faqs, what.answer if what else desc),
        "max_guests": 12,
        "packages": packages,
        "urls": {k: site + reverse(n, args=args, urlconf=settings.ROOT_URLCONF) for k, n, args in (
            ("week", "catalog:week", ()), ("stay", "catalog:stay", ()), ("faq", "core:faq", ()), ("about", "core:about", ()),
            ("contact", "core:contact", ()), ("terms", "core:legal", ("terms",)), ("privacy", "core:legal", ("privacy",)),
            ("cancellation", "core:legal", ("cancellation",)))},
    })


@require_GET
@cache_control(max_age=3600, public=True)
def robots_txt(request):
    return HttpResponse(f"User-agent: *\nAllow: /\n\nSitemap: {main_site(request)}/sitemap.xml\n", content_type="text/plain; charset=utf-8")


def to_main_site(request, path=""):
    """Anything but the landing page lives on the main site."""
    qs = request.META.get("QUERY_STRING", "")
    return HttpResponsePermanentRedirect(f"{main_site(request)}{request.path}{'?' + qs if qs else ''}")
