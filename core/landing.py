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

from catalog.models import FAQ, Festival, ItineraryDay, Package
from catalog.views import pass_with_rooms

# The explainer film (the client sends it later). Drop the files in static/landing/video/ and fill these in:
#   src    "landing/video/explainer.mp4" (static path, 16:9, H.264)    or
#   embed  "https://www.youtube-nocookie.com/embed/<id>"               (YouTube / Vimeo player URL)
#   poster "landing/video/explainer.jpg" (static path, 16:9 cover)
# While both src and embed are empty, the section shows a "coming soon" frame instead of a player.
VIDEO = {"src": "", "embed": "", "poster": "", "title": "SOULSKI in two minutes"}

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


def _schema(request, fest, pkg, weeks, faqs):
    """JSON-LD: one Event per festival week (with the pass as its offer) and the FAQ page."""
    origin, book = landing_origin(request), main_site(request) + _book_path()
    events = []
    for w in weeks:
        if not (w["start"] and w["end"]):
            continue
        events.append({
            "@type": "Event", "name": f"SOULSKI 2027 · Week {w['n']}",
            "description": "A seven-day Himalayan ski festival in Gulmarg, Kashmir by Social Ski Club: ski or snowboard "
                           "lessons with a personal instructor, snow yoga, Kashmiri Sufi Night, Wazwan dinner and the Après Ski Party.",
            "startDate": w["start"].isoformat(), "endDate": w["end"].isoformat(),
            "eventStatus": "https://schema.org/EventScheduled",
            "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
            "location": {"@type": "Place", "name": "Gulmarg",
                         "address": {"@type": "PostalAddress", "addressLocality": "Gulmarg", "addressRegion": "Jammu and Kashmir", "addressCountry": "IN"}},
            "image": [origin + static("img/brand/og-social-ski-club.jpg")],
            "organizer": {"@type": "Organization", "name": "Social Ski Club", "url": main_site(request)},
            "offers": {"@type": "Offer", "name": pkg.name, "price": pkg.price_now, "priceCurrency": "INR",
                       "availability": "https://schema.org/InStock", "url": f"{book}?package={pkg.slug}&w={w['n']}"} if pkg else None,
        })
    graph = events + [{"@type": "FAQPage", "mainEntity": [
        {"@type": "Question", "name": f.question, "acceptedAnswer": {"@type": "Answer", "text": f.answer}} for f in faqs]}]
    return json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False).replace("</", "<\\/")


@require_GET
def landing(request):
    fest = Festival.current()
    pkg = Package.objects.filter(is_popular=True).first() or Package.objects.order_by("price_per_person").first()
    weeks, faqs = _weeks(), _faqs()
    rooms = pass_with_rooms(pkg)
    twin = min((r["twin_now"] for r in rooms["rows"]), default=None)
    site = main_site(request)
    book = site + _book_path()
    return render(request, "landing/soulski.html", {
        "festival": fest, "pkg": pkg, "weeks": weeks, "faqs": faqs, "video": VIDEO,
        "presale": rooms["off"], "twin_from": twin, "room_rate_from": min((r["rate"] for r in rooms["rows"]), default=None),
        "site": site, "book": book, "book_pass": f"{book}?package={pkg.slug}" if pkg else book,
        "canonical": landing_origin(request) + "/", "schema": _schema(request, fest, pkg, weeks, faqs),
        "max_guests": 12,
    })


@require_GET
@cache_control(max_age=3600, public=True)
def robots_txt(request):
    return HttpResponse(f"User-agent: *\nAllow: /\n\nSitemap: {main_site(request)}/sitemap.xml\n", content_type="text/plain; charset=utf-8")


def to_main_site(request, path=""):
    """Anything but the landing page lives on the main site."""
    qs = request.META.get("QUERY_STRING", "")
    return HttpResponsePermanentRedirect(f"{main_site(request)}{request.path}{'?' + qs if qs else ''}")
