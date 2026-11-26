"""Search and social metadata for every page: title, description, canonical, robots, Open Graph / Twitter cards
and a schema.org JSON-LD graph that fits what the page is about.

One place for it all, so titles, descriptions and structured data stay consistent. The template tag
{% seo_head %} (core/templatetags/seo.py) calls page_meta() with the page's own context, so each page's
structured data comes from the same objects the page shows (packages, FAQs, the stay, the day plan...).

Brand naming: the company is Social Ski Club; the festival it runs is SOULSKI. The logo shown anywhere
(site, social cards, Google's knowledge panel) is the Social Ski Club logo.
"""
import re
from datetime import timedelta

from django.conf import settings
from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import strip_tags

from catalog.views import ROOMS
from core import dates

BRAND = "Social Ski Club"
BRAND_ALT = ["SocialSki Club", "Social Ski Club India"]
# Gulmarg village (gondola base), for Place / geo data
GEO = {"lat": 34.0484, "lng": 74.3805, "locality": "Gulmarg", "region": "Jammu and Kashmir", "postcode": "193403", "country": "IN"}
OG_IMAGE = ("img/brand/og-social-ski-club.jpg", 1200, 630)
OG_IMAGE_SQUARE = ("img/brand/og-social-ski-club-square.jpg", 1200, 1200)
LOGO = ("img/brand/logo-square.png", 600, 600)
HERO = "img/photos/b01-hero.jpg"

# Pages that should never appear in search results: account, booking flow, sign-in, admin.
NOINDEX_PREFIXES = ("accounts:", "bookings:", "admin:")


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
        self.packages = list(Package.objects.all())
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
    a, page = ctx.get("a"), ctx.get("page")
    return {
        "core:home": (
            f"{f.festival} · Gulmarg Ski Festival by {BRAND}",
            f"{f.festival} by {BRAND}: a {f.days}-day ski festival in {f.location}, {f.month}. Ski or snowboard lessons, "
            f"gear, après ski and stay, {f.size} guests a week.",
            None),
        "catalog:packages": (
            f"Gulmarg Ski Festival Passes & Prices {f.year} · {f.name}",
            f"The {f.name} Free Ride Pass{' ' + price if price else ''}: 4 ski or snowboard days with instructor and gear. "
            f"Add a room at Grand Mumtaz Resorts, twin sharing or solo, or join the Après Pass.",
            "Passes"),
        "catalog:week": (
            f"{f.days}-Day Gulmarg Ski Itinerary · {f.festival}",
            f"Day by day at {f.festival} in Gulmarg: 4 days of ski or snowboard lessons, snow yoga, bonfires, "
            f"a Wazwan dinner, the après ski party and a packing list.",
            "The Week"),
        "catalog:activities": (
            f"Gulmarg Snow Activities & Add-ons · {f.name}",
            f"Add more to your {f.name} week in {f.location}: snowmobile and ATV rides, ice skating, extra ski or "
            f"snowboard days and extra hotel nights. Prices per person.",
            "Activities"),
        "catalog:activity": (
            f"{a.name} in Gulmarg · {f.name} by {BRAND}" if a else "",
            plain(f"{a.summary} " + (f"{inr(a.price_per_person)} {a.price_unit}. " if a.is_addon else f"Included with {f.name} passes. ")
                  + f"{a.duration}. At {f.festival}, {f.location}.", 160) if a else "",
            a.name if a else ""),
        "catalog:stay": (
            f"Where You Stay in Gulmarg · Grand Mumtaz Resorts · {f.name}",
            f"Six nights at Grand Mumtaz Resorts Gulmarg with breakfast and dinner, added to the {f.name} Free Ride Pass. "
            f"Premium or Premium Executive room, twin sharing or solo.",
            "Stay"),
        "core:about": (
            f"About {BRAND} · The Team Behind {f.name}",
            f"Meet {BRAND}, the team behind {f.name}: a small-group ski festival in {f.location} with {f.size} guests "
            f"a week and certified instructors.",
            "About"),
        "core:faq": (
            f"Gulmarg Ski Trip FAQs: Cost, Lessons, Gear, Travel · {f.name}",
            f"Answers about {f.festival} in Gulmarg: cost, learning to ski as a beginner, gear, weather, altitude, "
            f"travel, stay, payment and cancellation.",
            "FAQ"),
        "core:safety": (
            f"Safety & Our Promises · {f.name} Gulmarg Ski Festival",
            f"How {BRAND} keeps {f.name} guests safe in Gulmarg: certified instructors, first aid, a bad-weather plan, "
            f"winter-ready 4x4 transfers and a team that replies.",
            "Safety & promises"),
        "core:contact": (
            f"Contact {BRAND} · {f.name} Gulmarg Ski Festival",
            f"Questions about {f.festival}? Contact {BRAND} by email{' or WhatsApp' if f.fest and f.fest.whatsapp else ''}. "
            f"We reply within a day about passes, dates, rooms and group bookings.",
            "Contact"),
        "core:legal": (
            f"{page.title} · {BRAND}" if page else "",
            f"The {page.title.lower()} for booking {f.festival}, the Gulmarg ski festival by {BRAND}. "
            f"Please read before you book." if page else "",
            page.title if page else ""),
        "accounts:dashboard": (f"My trip · {f.name}", "", None),
        "accounts:profile": (f"Profile · {f.name}", "", None),
        "accounts:booking": (f"Your booking · {f.name}", "", None),
        "accounts:login": (f"Sign in · {f.name}", "", None),
        "accounts:verify": (f"Enter your code · {f.name}", "", None),
        "bookings:builder": (f"Book your {f.name} pass · {BRAND}",
                             f"Choose a {f.name} pass, your week and add-ons, and send your booking request. We confirm within 24 hours.",
                             None),
    }


# ---------------------------------------------------------------- schema.org nodes
def _ids(base):
    return {"org": f"{base}/#organization", "site": f"{base}/#website", "event": f"{base}/#festival",
            "place": f"{base}/#gulmarg", "hotel": f"{base}/stay/#grand-mumtaz", "logo": f"{base}/#logo"}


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
    return {"@type": "WebSite", "@id": ids["site"], "url": origin(request) + "/", "name": f"{f.name} by {BRAND}",
            "alternateName": [f.name, BRAND, f"{f.name} Gulmarg"], "publisher": {"@id": ids["org"]}, "inLanguage": "en-IN"}


def place(ids):
    return {"@type": "Place", "@id": ids["place"], "name": "Gulmarg, Kashmir",
            "address": {"@type": "PostalAddress", "addressLocality": GEO["locality"], "addressRegion": GEO["region"],
                        "postalCode": GEO["postcode"], "addressCountry": GEO["country"]},
            "geo": {"@type": "GeoCoordinates", "latitude": GEO["lat"], "longitude": GEO["lng"]}}


def offers(request, f):
    out = []
    for p in f.packages:
        o = {"@type": "Offer", "name": p.name, "description": p.tagline, "price": p.price_now, "priceCurrency": "INR",
             "url": absolute(request, reverse("catalog:packages")) + f"#{p.slug}",
             "availability": "https://schema.org/InStock" if (f.places_left > 0 or not p.needs_batch) else "https://schema.org/SoldOut",
             "category": "primary"}
        if p.on_offer and f.fest.early_bird_ends:
            # the offer runs for bookings made *before* early_bird_ends, so its last day is the day before
            o["priceValidUntil"] = (f.fest.early_bird_ends - timedelta(days=1)).isoformat()
        out.append(o)
    return out


def festival_event(request, f, ids, detailed=True):
    if not f.start:
        return None
    ev = {
        "@type": "Festival", "@id": ids["event"], "name": f"{f.festival}: Himalayan Ski Festival in Gulmarg",
        "alternateName": [f.festival, f"{f.name} Ski Festival"],
        "description": (f"A {f.days}-day ski and snow festival in {f.location}, India, by {BRAND}: ski or snowboard lessons "
                        f"with a personal instructor, gear, snow yoga and sound meditation, bonfires, live music, a Kashmiri "
                        f"Wazwan dinner and the grand après ski party. {f.size} guests per week."),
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
        "keywords": "ski festival India, Gulmarg skiing, ski trip Kashmir, learn to ski, snowboarding, après ski",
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
            "image": image, "brand": {"@id": ids["org"]}, "category": "Ski trip add-on",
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
    canonical = base + request.path
    title, desc, crumb = _pages(f, context).get(view, (None, None, None))
    not_found = not match or context.get("response_status") == 404 or view == ""
    if not_found:
        title, desc = f"Page not found · {f.name}", ""
    title = title or f"{f.festival} · {BRAND}"
    desc = desc or _pages(f, context)["core:home"][1]
    noindex = not_found or view.startswith(NOINDEX_PREFIXES)

    page_type = {"core:about": "AboutPage", "core:contact": "ContactPage", "core:faq": "FAQPage",
                 "catalog:activities": "CollectionPage", "catalog:packages": "CollectionPage"}.get(view, "WebPage")
    page_id = canonical + "#webpage"
    webpage = {"@type": page_type, "@id": page_id, "url": canonical, "name": title, "description": desc,
               "isPartOf": {"@id": ids["site"]}, "inLanguage": "en-IN",
               "primaryImageOfPage": {"@type": "ImageObject", "url": absolute(request, static(OG_IMAGE[0])),
                                      "width": OG_IMAGE[1], "height": OG_IMAGE[2]}}
    graph = [organization(request, f, ids), website(request, f, ids)]
    if noindex:
        return _result(request, title, desc, canonical, True, graph + [webpage], view)

    # breadcrumbs: Home > [Activities >] Page
    if crumb:
        trail = [("Home", base + "/")]
        if view == "catalog:activity":
            trail.append(("Activities", absolute(request, reverse("catalog:activities"))))
        trail.append((crumb, canonical))
        webpage["breadcrumb"] = {"@type": "BreadcrumbList", "@id": canonical + "#breadcrumb", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": u} for i, (n, u) in enumerate(trail, 1)]}

    event = festival_event(request, f, ids, detailed=view in ("core:home", "catalog:packages"))
    extra = [place(ids)]
    if view == "core:home":
        webpage["about"] = {"@id": ids["event"]}
        webpage["mainEntity"] = {"@id": ids["event"]}
        extra.append(event)
    elif view == "catalog:packages":
        webpage["about"] = {"@id": ids["event"]}
        extra += [event, item_list(request, f"{f.name} festival passes",
                                   [(p.name, reverse("catalog:packages") + f"#{p.slug}") for p in f.packages])]
    elif view == "catalog:week":
        days = context.get("days") or []
        extra += [event, trip(request, f, ids, days)] if days else [event]
        if days:
            webpage["mainEntity"] = {"@id": absolute(request, reverse("catalog:week")) + "#trip"}
    elif view == "catalog:activities":
        acts = [a for g in context.get("groups", []) for a in g["items"]]
        extra += [event, item_list(request, f"{f.name} activities and add-ons", [(a.name, a.get_absolute_url()) for a in acts])]
    elif view == "catalog:activity" and context.get("a"):
        node = activity_node(request, f, ids, context["a"], canonical)
        webpage["mainEntity"] = {"@id": node["@id"]}
        extra += [event, node]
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
    elif view in ("core:about", "core:contact", "core:safety"):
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
