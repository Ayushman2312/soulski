"""Files search engines, AI crawlers and browsers ask for at the site root:
robots.txt, llms.txt, site.webmanifest, favicon.ico, apple-touch-icon.png and the IndexNow key."""
import json

from django.conf import settings
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.urls import reverse
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_GET

from catalog.models import FAQ, Activity, Festival, ItineraryDay, LegalPage, Package, RoomType, Stay

from .seo import BRAND, Facts, inr, origin, plain

BRAND_DIR = settings.BASE_DIR / "static" / "img" / "brand"

# Search and AI-answer crawlers we want to read the site (they all follow the same rules as everyone else).
AI_AND_SEARCH_BOTS = [
    "Googlebot", "Bingbot", "Applebot", "DuckDuckBot", "Google-Extended", "Applebot-Extended",
    "GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Claude-User",
    "PerplexityBot", "Perplexity-User", "Meta-ExternalAgent", "Amazonbot", "CCBot",
]
RULES = ["Allow: /", "Disallow: /admin/", "Disallow: /account/", "Disallow: /api/"]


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
        f"Each festival week hosts {f.size} guests for ski or snowboard lessons with a personal instructor, all the gear, "
        f"snow yoga and sound meditation, bonfires, live music, a Kashmiri Wazwan dinner and the grand après ski party. "
        f"Beginners are welcome: most guests are first-timers.",
        "",
        "## Key facts",
        f"- Festival: {f.festival} ({fest.tagline if fest else 'Himalayan Ski Festival'}), {fest.edition if fest else ''}".rstrip(", "),
        f"- Organiser: {BRAND}",
        f"- Where: Gulmarg, Jammu and Kashmir, India. Village altitude {fest.village_altitude_m if fest else 2650:,} m; "
        f"the Gulmarg gondola tops out at {fest.top_altitude_m if fest else 3980:,} m.",
        f"- When: {f.when}" + (f" ({len(f.batches)} festival weeks)" if len(f.batches) > 1 else ""),
        f"- Group size: {f.size} guests per week",
        f"- Nearest airport: {fest.airport if fest else 'Srinagar (SXR)'}, {fest.transfer_time if fest else 'about 2 hours'} by road to Gulmarg",
    ]
    if fest and fest.email:
        out.append(f"- Contact: {fest.email}")
    out += ["", "## Passes (price per person, INR)"]
    for p in Package.objects.all():
        price = inr(p.price_per_person)
        if p.on_offer:
            price = f"{inr(p.price_now)} {p.offer_kind.lower()} price for bookings made before {fest.early_bird_ends:%d %B %Y}, regular {inr(p.price_per_person)}"
        if p.accommodation_price:
            price += f" (festival pass {inr(p.festival_price)} + accommodation {inr(p.accommodation_price)})"
        out.append(f"- **{p.name}**: {price}. {p.tagline}. Includes: {'; '.join(p.all_includes())}.")
    rooms = list(RoomType.objects.all())
    if rooms:
        n = fest.nights if fest else 6
        out += ["", f"## Accommodation (not included in any pass; booked separately at extra cost, only by Festival Pass guests; {n} nights at Grand Mumtaz Resorts Gulmarg with breakfast and dinner)",
                "Priced per room, per night. Twin sharing: each guest pays half the room rate. Solo: the guest pays the whole rate."]
        out += [f"- **{r.name}**{' (' + r.note + ')' if r.note else ''}: {inr(r.price_per_night)} per room per night. "
                f"Per person for {n} nights: {inr(r.per_guest(RoomType.SHARED, n))} twin sharing, {inr(r.per_guest(RoomType.SOLO, n))} solo." for r in rooms]
        out.append("- Après Pass guests cannot book accommodation.")
    out += ["", "## Paid add-ons"]
    out += [f"- [{a.name}]({o}{a.get_absolute_url()}): {inr(a.price_per_person)} {a.price_unit}. {a.summary}"
            for a in Activity.objects.filter(is_active=True, is_addon=True)]
    stay = Stay.objects.first()
    if stay:
        out += ["", "## Stay", f"- {stay.name} ({stay.location}): {plain(stay.summary)} Rooms: {', '.join(stay.room_list())}."]
    days = [d for d in ItineraryDay.objects.all() if d.week == (f.batches[0]["n"] if f.batches else 1)]
    if days:
        out += ["", "## A festival week, day by day"]
        out += [f"- Day {d.number}: {d.title}. {plain('; '.join(x['item'] for x in d.schedule_list()), 220)}" for d in days]
    out += [
        "", "## Pages",
        f"- [Home]({o}/): the festival at a glance",
        f"- [Passes and prices]({url('catalog:packages')}): the Festival Pass, accommodation and the Après Pass",
        f"- [The Week]({url('catalog:week')}): the day-by-day itinerary and packing list",
        f"- [Activities]({url('catalog:activities')}): paid add-ons with prices",
        f"- [Stay]({url('catalog:stay')}): Grand Mumtaz Resorts Gulmarg and room types",
        f"- [FAQ]({url('core:faq')}): cost, lessons, gear, weather, travel, payment and cancellation",
        f"- [Safety and promises]({url('core:safety')}): instructors, first aid, bad-weather plan, our promises",
        f"- [About {BRAND}]({url('core:about')})",
        f"- [Contact]({url('core:contact')})",
        f"- [Book a pass]({url('bookings:builder')})",
        "", "## Frequently asked questions",
    ]
    for q in FAQ.objects.all():
        out += ["", f"### {q.question}", plain(q.answer)]
    out += ["", "## Policies"] + [f"- [{p.title}]({o}{p.get_absolute_url()})" for p in LegalPage.objects.all()]
    if f.sample:
        out += ["", "_Note: some details on this site (photos, contact numbers, partner names) are still samples until confirmed._"]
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
            {"src": static("img/brand/icon-192.png"), "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": static("img/brand/icon-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": static("img/brand/icon-maskable-512.png"), "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            {"src": static("img/brand/favicon.svg"), "sizes": "any", "type": "image/svg+xml"},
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


favicon_ico = _brand_file("favicon.ico", "image/x-icon")
apple_touch_icon = _brand_file("apple-touch-icon.png", "image/png")


@require_GET
def indexnow_key(request, key):
    if not settings.INDEXNOW_KEY or key != settings.INDEXNOW_KEY:
        raise Http404
    return HttpResponse(settings.INDEXNOW_KEY, content_type="text/plain; charset=utf-8")
