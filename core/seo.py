"""Search and social metadata for every page: title, description, canonical, robots, Open Graph / Twitter cards
and a schema.org JSON-LD graph that fits what the page is about.

One place for it all, so titles, descriptions and structured data stay consistent. The template tag
{% seo_head %} (core/templatetags/seo.py) calls page_meta() with the page's own context, so each page's
structured data comes from the same objects the page shows (packages, FAQs, the stay, the day plan...).

Brand naming: the company is Social Ski Club; the festival it runs is SOULSKI. The logo shown anywhere
(site, social cards, Google's knowledge panel) is the Social Ski Club logo.
"""
import re

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import strip_tags

from catalog.views import ROOMS
from core import dates

BRAND = "Social Ski Club"
BRAND_ALT = ["SocialSkiClub", "SocialSki Club", "Social Ski Club India"]
# Gulmarg village (gondola base), for Place / geo data
GEO = {"lat": 34.0484, "lng": 74.3805, "locality": "Gulmarg", "region": "Jammu and Kashmir", "postcode": "193403", "country": "IN"}
OG_IMAGE = ("img/brand/og-social-ski-club.jpg", 1200, 630)
OG_IMAGE_SQUARE = ("img/brand/og-social-ski-club-square.jpg", 1200, 1200)
LOGO = ("img/brand/logo-square.png", 600, 600)
HERO = "img/photos/b01-hero.jpg"

# Pages that should never appear in search results: account, booking flow, sign-in, admin.
NOINDEX_PREFIXES = ("accounts:", "bookings:", "passes:", "admin:")


def inr(n):
    s = str(int(n))
    if len(s) > 3:
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", s[:-3])
        s = f"{head},{s[-3:]}"
    return f"₹{s}"


def origin(request):
    return settings.SITE_URL or f"{request.scheme}://{request.get_host()}"


def absolute(request, path):
    return path if path.startswith("http") else origin(request) + path


def plain(text, limit=None):
    """Answer text for JSON-LD / meta: no HTML, bullets flattened, whitespace collapsed."""
    t = strip_tags(text or "").replace("•", "").replace("\r", "")
    t = re.sub(r"\s*\n\s*", " ", t)
    t = re.sub(r"\s{2,}", " ", t).strip()
    if limit and len(t) > limit:
        t = t[: limit - 1].rsplit(" ", 1)[0].rstrip(",.;:") + "…"
    return t


def passes_summary(packages):
    """What the festival passes hold, in one or two sentences for structured data and llms.txt. The three passes
    (client, 13 Dec 2026) share the core of the week; the extras differ, so no festival-wide text may promise them."""
    slugs = {p.slug for p in packages}
    if not {"platinum", "gold", "silver"} <= slugs:
        return ""
    return ("Three festival passes: Platinum, Gold and Silver. Every pass includes six nights of accommodation with "
            "breakfast and dinner (a 4-star property with Platinum and Gold, a 3-star property with Silver), 5 days of "
            "skiing or snowboarding with a personal instructor, all the gear, airport and daily slope transfers, a Gondola "
            "pass and a bonfire. The Platinum and Gold Passes add a Kashmiri Wazwan dinner, the après ski party and a "
            "dedicated trip captain; the Platinum Pass also adds the Kashmiri Sufi Night and yoga and sound meditation.")


def pass_offer_text(p):
    """One pass as an Offer's description: what it includes, what it leaves out and how to reserve it."""
    out = f"{p.tagline}. Includes: {'; '.join(p.all_includes())}."
    if p.excludes_list():
        out += f" Not included: {'; '.join(p.excludes_list())}."
    return out + f" Reserve with {inr(p.deposit_per_person)} per person; the balance is due 30 days before the festival."


def _social_url(url):
    """Only real profile links (not a bare https://instagram.com/ placeholder) go into sameAs."""
    if not url:
        return None
    path = url.split("//", 1)[-1].split("/", 1)[1:] or [""]
    return url if path[0].strip("/") else None


class Facts:
    """Festival facts in the forms the metadata needs. Built once per page."""

    def __init__(self, fest):
        from catalog.models import Package

        self.fest = fest
        self.packages = list(Package.objects.active())
        self.batches = fest.batches() if fest else []
        if self.batches:
            self.start, self.end = min(b["start"] for b in self.batches), max(b["end"] for b in self.batches)
        else:
            self.start, self.end = (fest.start_date, fest.end_date) if fest else (None, None)
        self.year = self.start.year if self.start else ""
        self.name = fest.name if fest else "SOULSKI"
        self.festival = f"{self.name} {self.year}".strip()  # SOULSKI 2027
        self.location = fest.location if fest else "Gulmarg, Kashmir"
        self.days = fest.days if fest else 7
        self.size = fest.batch_size if fest else 25
        week_passes = [p for p in self.packages if p.needs_batch] or self.packages
        self.from_price = min((p.price_now for p in week_passes), default=None)
        self.places_left = sum(b["left"] for b in self.batches) if self.batches else self.size
        if self.batches:
            self.when = dates.spans([(b["start"], b["end"]) for b in self.batches], year=True, html=False)
        elif self.start:
            self.when = f"{dates.span(self.start, self.end, html=False)} {self.year}"
        else:
            self.when = ""
        self.sample = bool(fest and fest.is_sample)
        self.month = f"{self.start:%b %Y}" if self.start else ""


# ---------------------------------------------------------------- titles and descriptions per page
def _pages(f, ctx):
    """view name -> (title, description, breadcrumb label). Titles stay under ~60 characters, descriptions ~155."""
    price = inr(f.from_price) if f.from_price else ""
    a, page, h = ctx.get("a"), ctx.get("page"), ctx.get("h")
    return {
        "core:highlight": (
            f"{h['title']} at {f.name} · Gulmarg Ski Festival" if h else "",
            plain(f"{h['line']} " + ", ".join(i["label"] for i in h["items"]) + ".", 160) if h else "",
            h["title"] if h else ""),
        "core:home": (
            f"{f.festival} · Gulmarg Ski Festival by {BRAND}",
            f"{f.festival} by {BRAND}: a {f.days}-day ski festival in {f.location}, {f.month}. Ski or snowboard lessons, "
            f"gear, après ski and accommodation, {f.size} guests a week.",
            None),
        "catalog:week": (
            f"{f.days}-Day Gulmarg Ski Itinerary · {f.festival}",
            f"Day by day at {f.festival} in Gulmarg: 5 days of ski or snowboard lessons, snow yoga, bonfires, "
            f"a Wazwan dinner, the après ski party and a packing list.",
            "Festival Highlight"),
        "catalog:stay": (
            f"Accommodation in Gulmarg · Grand Mumtaz Resorts · {f.name}",
            f"Accommodation in Gulmarg for {f.name}: six nights with breakfast and dinner, included in every festival pass "
            f"(Platinum, Gold and Silver). Grand Mumtaz Resorts Gulmarg and its rooms.",
            "Accommodation"),
        "core:about": (
            f"About {BRAND} · Founded by Mihir Golani · {f.name}",
            f"{BRAND} was founded by backcountry snowboarder Mihir Golani after five winters in Gulmarg. "
            f"{f.name}: ski by day, après ski by night, {f.size} guests a week.",
            "About"),
        "core:faq": (
            f"Gulmarg Ski Festival FAQs: Cost, Lessons, Gear, Travel · {f.name}",
            f"Answers about {f.festival} in Gulmarg: cost, learning to ski as a beginner, gear, weather, altitude, "
            f"travel, accommodation, payment and cancellation.",
            "FAQ"),
        "core:contact": (
            f"Contact {BRAND} · {f.name} Gulmarg Ski Festival",
            f"Questions about {f.festival}? Contact {BRAND} by email{' or WhatsApp' if f.fest and f.fest.whatsapp else ''}. "
            f"Ask us about the festival passes, dates, rooms and group bookings.",
            "Contact"),
        "core:legal": (
            f"{page.title} · {BRAND}" if page else "",
            f"The {page.title.lower()} for booking {f.festival}, the Gulmarg ski festival by {BRAND}. "
            f"Please read before you book." if page else "",
            page.title if page else ""),
        "accounts:dashboard": (f"My festival · {f.name}", "", None),
        "accounts:profile": (f"Profile · {f.name}", "", None),
        "accounts:booking": (f"Your booking · {f.name}", "", None),
        "accounts:login": (f"Sign in · {f.name}", "", None),
        "accounts:verify": (f"Enter your code · {f.name}", "", None),
        # Book Now replaced the Passes page (27 Nov 2026): it shows the Platinum, Gold and Silver passes (13 Dec 2026), so it is indexed
        "bookings:builder": (f"Book a {f.name} Festival Pass · Gulmarg Ski Festival {f.year}",
                             f"{f.name} Platinum, Gold and Silver passes{' from ' + price if price else ''}: six nights' accommodation with "
                             f"breakfast and dinner, 5 ski or snowboard days with instructor and gear. Pay the deposit by UPI or bank transfer.",
                             "Book now"),
        # event passes, apart from the festival (28 Dec 2026)
        "passes:choose": (f"Get your passes · {BRAND}", f"Choose your passes from {BRAND} and pay securely by UPI or bank transfer.", None),
        "passes:details": (f"Your details · {BRAND}", "", None),
    }


# ---------------------------------------------------------------- schema.org nodes
def _ids(base):
    return {"org": f"{base}/#organization", "site": f"{base}/#website", "event": f"{base}/#festival",
            "place": f"{base}/#gulmarg", "hotel": f"{base}/accommodation/#grand-mumtaz", "logo": f"{base}/#logo"}


def organization(request, f, ids):
    fest = f.fest
    org = {
        "@type": "Organization", "@id": ids["org"], "name": BRAND, "alternateName": BRAND_ALT,
        "url": origin(request) + "/",
        "logo": {"@type": "ImageObject", "@id": ids["logo"], "url": absolute(request, static(LOGO[0])),
                 "width": LOGO[1], "height": LOGO[2], "caption": BRAND},
        "image": {"@id": ids["logo"]},
        "description": f"{BRAND} creates and runs {f.name}, a small-group Himalayan ski festival in {f.location}, India.",
        "areaServed": {"@type": "Country", "name": "India"},
        "address": {"@type": "PostalAddress", "addressLocality": GEO["locality"], "addressRegion": GEO["region"],
                    "postalCode": GEO["postcode"], "addressCountry": GEO["country"]},
        "founder": {"@type": "Person", "name": "Mihir Golani", "jobTitle": "Founder",
                    "sameAs": ["https://www.instagram.com/mihirgolani/"]},
        "knowsAbout": ["Skiing", "Snowboarding", "Ski lessons for beginners", "Gulmarg", "Ski festivals", "Après ski"],
    }
    if fest and fest.email:
        org["email"] = fest.email
        point = {"@type": "ContactPoint", "contactType": "customer support", "email": fest.email,
                 "areaServed": "IN", "availableLanguage": ["English"]}
        if fest.phone and not f.sample:
            org["telephone"] = point["telephone"] = fest.phone
        org["contactPoint"] = point
    same = [u for u in (_social_url(fest.instagram), _social_url(fest.youtube)) if u] if fest else []
    if same:
        org["sameAs"] = same
    return org


def website(request, f, ids):
    # The site name Google shows above each result (client, 11 Dec 2026): the brand alone, the same in og:site_name,
    # so Google uses "Social Ski Club" instead of falling back to the domain. Page titles still lead with the festival.
    return {"@type": "WebSite", "@id": ids["site"], "url": origin(request) + "/", "name": BRAND,
            "alternateName": ["SocialSkiClub", "SocialSki Club", f"{f.name} by {BRAND}"], "publisher": {"@id": ids["org"]}, "inLanguage": "en-IN"}


def place(ids):
    return {"@type": "Place", "@id": ids["place"], "name": "Gulmarg, Kashmir",
            "address": {"@type": "PostalAddress", "addressLocality": GEO["locality"], "addressRegion": GEO["region"],
                        "postalCode": GEO["postcode"], "addressCountry": GEO["country"]},
            "geo": {"@type": "GeoCoordinates", "latitude": GEO["lat"], "longitude": GEO["lng"]}}


def offers(request, f):
    out = []
    for p in f.packages:
        o = {"@type": "Offer", "name": p.name, "description": pass_offer_text(p), "price": p.price_now, "priceCurrency": "INR",
             "url": absolute(request, reverse("bookings:builder")) + f"?package={p.slug}",
             "availability": "https://schema.org/InStock" if (f.places_left > 0 or not p.needs_batch) else "https://schema.org/SoldOut",
             "category": "primary"}
        if p.on_offer and f.fest.early_bird_ends:
            # early_bird_ends is the offer's last day (inclusive)
            o["priceValidUntil"] = f.fest.early_bird_ends.isoformat()
        out.append(o)
    return out


def festival_event(request, f, ids, detailed=True):
    if not f.start:
        return None
    ev = {
        "@type": "Festival", "@id": ids["event"], "name": f"{f.festival}: Himalayan Ski Festival in Gulmarg",
        "alternateName": [f.festival, f"{f.name} Ski Festival"],
        # what each guest gets depends on the pass (13 Dec 2026), so the description says which pass holds what
        "description": " ".join(filter(None, (
            f"A {f.days}-day ski and snow festival in {f.location}, India, by {BRAND}, for {f.size} guests per week.",
            passes_summary(f.packages)))),
        "startDate": f.start.isoformat(), "endDate": f.end.isoformat(),
        "eventStatus": "https://schema.org/EventScheduled",
        "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
        "location": {"@id": ids["place"]},
        "image": [absolute(request, static(HERO)), absolute(request, static(OG_IMAGE[0])), absolute(request, static(OG_IMAGE_SQUARE[0]))],
        "organizer": {"@id": ids["org"]},
        "url": origin(request) + "/",
        "maximumAttendeeCapacity": f.size * max(1, len(f.batches)),
        "remainingAttendeeCapacity": f.places_left,
        "isAccessibleForFree": False,
        "inLanguage": "en-IN",
        "keywords": "ski festival India, Gulmarg skiing, ski festival Kashmir, learn to ski, snowboarding, après ski",
    }
    if detailed:
        ev["offers"] = offers(request, f)
        if len(f.batches) > 1:
            ev["subEvent"] = [{
                "@type": "Event", "name": f"{f.festival} · Week {b['n']}",
                "startDate": b["start"].isoformat(), "endDate": b["end"].isoformat(),
                "eventStatus": "https://schema.org/EventScheduled",
                "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
                "location": {"@id": ids["place"]}, "organizer": {"@id": ids["org"]},
                "image": absolute(request, static(HERO)),
                "maximumAttendeeCapacity": b["size"], "remainingAttendeeCapacity": b["left"],
                "url": absolute(request, reverse("catalog:week")) + f"?w={b['n']}",
                "description": f"Week {b['n']} of {f.festival} in {f.location}, {dates.span(b['start'], b['end'], html=False)} {b['end'].year}.",
            } for b in f.batches]
    return ev


def faq_page(request, faqs, page_id):
    items = [{"@type": "Question", "name": q.question, "acceptedAnswer": {"@type": "Answer", "text": plain(q.answer)}} for q in faqs]
    return {"@type": "FAQPage", "@id": page_id, "mainEntity": items} if items else None


def hotel(request, stay, ids):
    return {
        "@type": "Hotel", "@id": ids["hotel"], "name": stay.name, "description": plain(stay.description or stay.summary),
        "url": absolute(request, reverse("catalog:stay")),
        "image": [absolute(request, static(p)) for p in [stay.image, "img/stay/grand-mumtaz-exterior-2.webp"] + stay.gallery_list()
                  + [ph for room in ROOMS for row in room["rows"] for ph, _, _ in row]][:8],
        "address": {"@type": "PostalAddress", "addressLocality": GEO["locality"], "addressRegion": GEO["region"],
                    "postalCode": GEO["postcode"], "addressCountry": GEO["country"]},
        "geo": {"@type": "GeoCoordinates", "latitude": GEO["lat"], "longitude": GEO["lng"]},
        "amenityFeature": [{"@type": "LocationFeatureSpecification", "name": a, "value": True} for a in stay.amenity_list()],
        "containedInPlace": {"@id": ids["place"]},
    }


def trip(request, f, ids, days):
    return {
        "@type": "TouristTrip", "@id": absolute(request, reverse("catalog:week")) + "#trip",
        "name": f"{f.festival}: {f.days}-day ski week in Gulmarg",
        "description": f"The day-by-day plan for a {f.name} festival week in {f.location}.",
        "touristType": ["Beginner skiers", "Snowboarders", "Groups of friends", "Solo travellers"],
        "provider": {"@id": ids["org"]}, "subjectOf": {"@id": ids["event"]},
        "itinerary": {"@type": "ItemList", "numberOfItems": len(days), "itemListElement": [{
            "@type": "ListItem", "position": i,
            "name": f"Day {d.number}: {d.title}" + (f" ({dates.nice(d.date, html=False)})" if d.date else ""),
            "description": plain("; ".join(x["item"] for x in d.schedule_list()), 300)} for i, d in enumerate(days, 1)]},
        "offers": offers(request, f),
    }


def activity_node(request, f, ids, a, url):
    image = absolute(request, static(a.image))
    if a.is_addon:
        return {
            "@type": "Product", "@id": url + "#product", "name": f"{a.name} · {f.name} Gulmarg", "description": plain(a.description or a.summary),
            "image": image, "brand": {"@id": ids["org"]}, "category": "Ski festival add-on",
            "offers": {"@type": "Offer", "price": a.price_per_person, "priceCurrency": "INR", "url": url,
                       "availability": "https://schema.org/InStock", "seller": {"@id": ids["org"]},
                       "description": a.price_unit},
        }
    return {"@type": "TouristAttraction", "@id": url + "#activity", "name": a.name, "description": plain(a.description or a.summary),
            "image": image, "containedInPlace": {"@id": ids["place"]}, "isAccessibleForFree": False}


def item_list(request, name, items):
    return {"@type": "ItemList", "name": name, "numberOfItems": len(items), "itemListElement": [
        {"@type": "ListItem", "position": i, "name": n, "url": absolute(request, u)} for i, (n, u) in enumerate(items, 1)]}


# ---------------------------------------------------------------- the whole head for one page
def page_meta(context):
    from catalog.models import FAQ, Activity

    request = context["request"]
    match = getattr(request, "resolver_match", None)
    view = match.view_name if match else ""
    f = Facts(context.get("festival"))
    base, ids = origin(request), _ids(origin(request))
    from .private_links import is_private

    private = is_private(request.path)
    canonical = base + ("/book/" if private else request.path)  # never the private token (3 Dec 2026)
    title, desc, crumb = _pages(f, context).get(view, (None, None, None))
    not_found = not match or context.get("response_status") == 404 or view == ""
    if not_found:
        title, desc = f"Page not found · {f.name}", ""
    title = title or f"{f.festival} · {BRAND}"
    desc = desc or _pages(f, context)["core:home"][1]
    noindex = private or not_found or view.startswith(NOINDEX_PREFIXES)

    page_type = {"core:about": "AboutPage", "core:contact": "ContactPage", "core:faq": "FAQPage"}.get(view, "WebPage")
    page_id = canonical + "#webpage"
    webpage = {"@type": page_type, "@id": page_id, "url": canonical, "name": title, "description": desc,
               "isPartOf": {"@id": ids["site"]}, "inLanguage": "en-IN",
               "primaryImageOfPage": {"@type": "ImageObject", "url": absolute(request, static(OG_IMAGE[0])),
                                      "width": OG_IMAGE[1], "height": OG_IMAGE[2]}}
    graph = [organization(request, f, ids), website(request, f, ids)]
    if private:
        return {**_result(request, title, desc, canonical, True, graph, view), "private": True}
    if noindex:
        return _result(request, title, desc, canonical, True, graph + [webpage], view)

    # breadcrumbs: Home > Page
    if crumb:
        trail = [("Home", base + "/")]
        trail.append((crumb, canonical))
        webpage["breadcrumb"] = {"@type": "BreadcrumbList", "@id": canonical + "#breadcrumb", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(trail, 1)]}

    event = festival_event(request, f, ids, detailed=view in ("core:home", "bookings:builder"))
    extra = [place(ids)]
    if view == "core:home":
        webpage["about"] = {"@id": ids["event"]}
        webpage["mainEntity"] = {"@id": ids["event"]}
        extra.append(event)
    elif view == "bookings:builder":
        webpage["about"] = {"@id": ids["event"]}
        extra += [event, item_list(request, f"{f.name} festival passes",
                                   [(p.name, reverse("bookings:builder") + f"?package={p.slug}") for p in f.packages])]
    elif view == "catalog:week":
        days = context.get("days") or []
        extra += [event, trip(request, f, ids, days)] if days else [event]
        if days:
            webpage["mainEntity"] = {"@id": absolute(request, reverse("catalog:week")) + "#trip"}
    elif view == "catalog:stay":
        stays = list(context.get("stays") or [])
        if stays:
            extra.append(hotel(request, stays[0], ids))
            webpage["about"] = {"@id": ids["hotel"]}
        extra.append(event)
    elif view == "core:faq":
        # the one page that carries FAQPage markup (Google: mark up each question once, on its main page)
        faqs = [q for g in context.get("groups", []) for q in g["items"]] or list(FAQ.objects.all())
        node = faq_page(request, faqs, page_id)
        if node:
            webpage.update({k: v for k, v in node.items() if k != "@type"})
        extra.append(event)
    elif view in ("core:about", "core:contact"):
        webpage["about"] = {"@id": ids["org"]}
        if view == "core:contact":
            webpage["mainEntity"] = {"@id": ids["org"]}
        extra.append(event)
    graph += [webpage] + [n for n in extra if n]
    return _result(request, title, desc, canonical, False, graph, view)


def _result(request, title, desc, canonical, noindex, graph, view):
    og_type = "website"
    return {
        "title": title, "description": desc, "canonical": canonical, "noindex": noindex,
        "og_type": og_type, "view": view,
        "image": absolute(request, static(OG_IMAGE[0])), "image_w": OG_IMAGE[1], "image_h": OG_IMAGE[2],
        "image_square": absolute(request, static(OG_IMAGE_SQUARE[0])),
        "image_alt": f"{BRAND} logo: ski goggles with a sun rising over the mountains",
        "jsonld": {"@context": "https://schema.org", "@graph": graph},
        "google_verify": settings.GOOGLE_SITE_VERIFICATION, "bing_verify": settings.BING_SITE_VERIFICATION,
    }
