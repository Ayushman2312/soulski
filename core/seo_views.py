"""Files search engines, AI crawlers and browsers ask for at the site root:
robots.txt, llms.txt, site.webmanifest, favicon.ico, apple-touch-icon.png and the IndexNow key."""
import json

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from catalog.models import FAQ, Activity, Festival, ItineraryDay, LegalPage, Package, Stay

from .seo import BRAND, Facts, inr, origin, passes_summary, plain

BRAND_DIR = settings.BASE_DIR / "static" / "img" / "brand"

# Search and AI-answer crawlers we want to read the site (they all follow the same rules as everyone else).
AI_AND_SEARCH_BOTS = [
    "Googlebot", "Bingbot", "Applebot", "DuckDuckBot", "Google-Extended", "Applebot-Extended",
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
    "PerplexityBot", "Perplexity-User", "Meta-ExternalAgent", "Amazonbot", "CCBot",
]
# Book Now (/book/, with its payment and review pages) and the guest Account pages (/account/) are kept out of
# search and AI crawlers (client, 12 Dec 2026); every other page may be crawled.
RULES = ["Allow: /", "Disallow: /book/", "Disallow: /account/", "Disallow: /admin/", "Disallow: /api/"]


@require_GET
@cache_control(max_age=86400, public=True)
def robots_txt(request):
    lines = ["# SOULSKI by Social Ski Club", "User-agent: *", *RULES, ""]
    lines += [f"User-agent: {bot}" for bot in AI_AND_SEARCH_BOTS] + RULES + [""]
    lines += [f"Sitemap: {origin(request)}/sitemap.xml", f"# AI-readable summary: {origin(request)}/llms.txt", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


@require_GET
@cache_control(max_age=3600, public=True)
def llms_txt(request):
    """A plain Markdown brief of the festival for AI assistants (llmstxt.org format), built from live content."""
    fest = Festival.current()
    f = Facts(fest)
    o = origin(request)
    url = lambda name, *a: o + reverse(name, args=a)
    out = [
        f"# {f.name} by {BRAND}",
        "",
        f"> {f.festival} is a {f.days}-day Himalayan ski festival in {f.location}, India, created and run by {BRAND}. "
        f"Each festival week hosts {f.size} guests. {passes_summary(f.packages)} "
        f"Beginners are welcome: most guests are first-timers.",
        "",
        "## Key facts",
        f"- Festival: {f.festival} ({fest.tagline if fest else 'Himalayan Ski Festival'}), {fest.edition if fest else ''}".rstrip(", "),
        f"- Organiser: {BRAND}",
        f"- Where: Gulmarg, Jammu and Kashmir, India. The Gulmarg gondola tops out at {fest.top_altitude_m if fest else 3980:,} m.",
        f"- When: {f.when}" + (f" ({len(f.batches)} festival weeks)" if len(f.batches) > 1 else ""),
        f"- Group size: {f.size} guests per week",
        f"- Nearest airport: {fest.airport if fest else 'Srinagar (SXR)'}, {fest.transfer_time if fest else 'about 2 hours'} by road to Gulmarg",
    ]
    if fest and fest.email:
        out.append(f"- Contact: {fest.email}")
    out += ["", "## Passes (price per person, INR)"]
    for p in Package.objects.active():
        price = inr(p.price_per_person)
        if p.on_offer:
            price = f"{inr(p.price_now)} {p.offer_kind.lower()} price for bookings made by {fest.early_bird_ends:%d %B %Y}, regular {inr(p.price_per_person)}"
        if p.accommodation_price:
            price += f" (festival pass {inr(p.festival_price)} + accommodation {inr(p.accommodation_price)})"
        out.append(f"- **{p.name}**: {price}. {p.tagline}. Includes: {'; '.join(p.all_includes())}.")
    # accommodation is in every pass (13 Dec 2026): no separate room prices
    out += ["", f"Every pass includes {fest.nights if fest else 6} nights of accommodation with breakfast and dinner: "
            "a 4-star property with the Platinum and Gold Passes, a 3-star property with the Silver Pass."]
    out += ["", "## Paid add-ons"]
    out += [f"- [{a.name}]({o}{a.get_absolute_url()}): {inr(a.price_per_person)} {a.price_unit}. {a.summary}"
            for a in Activity.objects.filter(is_active=True, is_addon=True)]
    stay = Stay.objects.first()
    if stay:
        out += ["", "## Accommodation", f"- {stay.name} ({stay.location}): {plain(stay.summary)} Rooms: {', '.join(stay.room_list())}."]
    days = [d for d in ItineraryDay.objects.all() if d.week == (f.batches[0]["n"] if f.batches else 1)]
    if days:
        out += ["", "## A festival week, day by day"]
        out += [f"- Day {d.number}: {d.title}. {plain('; '.join(x['item'] for x in d.schedule_list()), 220)}" for d in days]
    out += [
        "", "## Pages",
        f"- [Home]({o}/): the festival at a glance",
        f"- [Book now]({url('bookings:builder')}): the Platinum, Gold and Silver passes and add-ons",
        f"- [Festival Highlight]({url('catalog:week')}): the four elements of the festival, the day-by-day itinerary and packing list",
        f"- [Accommodation]({url('catalog:stay')}): Grand Mumtaz Resorts Gulmarg and room types",
        f"- [FAQ]({url('core:faq')}): cost, lessons, gear, weather, travel, payment and cancellation",
        f"- [About {BRAND}]({url('core:about')})",
        f"- [Contact]({url('core:contact')})",
        "", "## Frequently asked questions",
    ]
    for q in FAQ.objects.all():
        out += ["", f"### {q.question}", plain(q.answer)]
    out += ["", "## Policies"] + [f"- [{p.title}]({o}{p.get_absolute_url()})" for p in LegalPage.objects.all()]
    return HttpResponse("\n".join(out) + "\n", content_type="text/plain; charset=utf-8")


@require_GET
@cache_control(max_age=86400, public=True)
def webmanifest(request):
    from django.templatetags.static import static

    fest = Festival.current()
    name = fest.name if fest else "SOULSKI"
    data = {
        "name": f"{name} by {BRAND}", "short_name": name, "id": "/", "start_url": "/", "scope": "/",
        "description": f"{name}: a Himalayan ski festival in Gulmarg, Kashmir, by {BRAND}.",
        "display": "standalone", "background_color": "#12261F", "theme_color": "#12261F", "lang": "en-IN",
        "icons": [
            # the circle icon, as in the page's own icon links (templates/partials/favicons.html). The maskable one stays
            # full-bleed: Android crops it to its own shape, so it needs no circle of its own.
            {"src": static("img/brand/icon-round-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("img/brand/icon-round-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": static("img/brand/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": static("img/brand/favicon-round.svg"), "sizes": "any", "type": "image/svg+xml"},
        ],
    }
    return HttpResponse(json.dumps(data, ensure_ascii=False), content_type="application/manifest+json")


def _brand_file(name, content_type):
    @require_GET
    @cache_control(max_age=604800, public=True)
    def view(request):
        path = BRAND_DIR / name
        if not path.exists():
            raise Http404
        return FileResponse(open(path, "rb"), content_type=content_type)
    return view


# browsers and search engines ask for these root files on both the main site and the landing page, whatever the
# page links to: they serve the circle icon too (the square originals stay in static/img/brand/)
favicon_ico = _brand_file("favicon-round.ico", "image/x-icon")
apple_touch_icon = _brand_file("apple-touch-icon-round.png", "image/png")


@require_GET
def indexnow_key(request, key):
    if not settings.INDEXNOW_KEY or key != settings.INDEXNOW_KEY:
        raise Http404
    return HttpResponse(settings.INDEXNOW_KEY, content_type="text/plain; charset=utf-8")
