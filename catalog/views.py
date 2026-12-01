from django.shortcuts import render

from .models import FAQ, Activity, Festival, ItineraryDay, RoomType, Stay

# Room categories at Grand Mumtaz Resorts Gulmarg, with the client's photos and wording only (WhatsApp, 26 Nov 2026).
# Shown in the home Accommodation section and on the Stay page.
ROOMS = [
    # rows of (photo, width, height): each row is shown at one height with every photo uncropped.
    # Client, 27 Nov 2026: Premium Room in the order bedroom, wardrobe, bathroom; Premium Executive Room uses
    # only its two bedroom photos and the bathtub (the bedroom that was shown there is the Premium Room's).
    {"slug": "premium", "name": "Premium Room", "note": "",
     "rows": [[("img/stay/rooms/premium-0-bedroom.webp", 1080, 599), ("img/stay/rooms/premium-2-wardrobe.webp", 1280, 710),
               ("img/stay/rooms/premium-1-bathroom.webp", 1080, 797)]]},
    {"slug": "executive", "name": "Premium Executive Room", "note": "Bigger in size and Bathtub",
     "rows": [[("img/stay/rooms/executive-1-bedroom.webp", 1080, 594), ("img/stay/rooms/executive-2-bedroom.webp", 1080, 593),
               ("img/stay/rooms/executive-4-bathtub.webp", 1080, 799)]]},
]


def rooms_with_prices():
    """ROOMS (photos) with each room type's prices for the festival's nights, per person: twin sharing and solo."""
    fest = Festival.current()
    nights = fest.nights if fest else 6
    types = {r.slug: r for r in RoomType.objects.all()}
    out = []
    for room in ROOMS:
        r = types.get(room["slug"])
        out.append({**room, "nights": nights, "rate": r.price_per_night if r else None,
                    "twin_night": r.night_rate(RoomType.SHARED) if r else None,  # per person, per night, twin sharing
                    "shared": r.per_guest(RoomType.SHARED, nights) if r else None,
                    "solo": r.per_guest(RoomType.SOLO, nights) if r else None})
    return out


def pass_with_rooms(pkg, rooms=None):
    """Festival Pass + Accommodation, per person for the festival's nights (client, 1 Dec 2026): the pass price plus
    each room's single / twin sharing cost, and the same less the pre-sale discount for booking both (Package.stay_discount_now)."""
    if not pkg:
        return {"pass": None, "off": 0, "rows": []}
    rooms = rooms if rooms is not None else rooms_with_prices()
    price, off = pkg.price_now, pkg.stay_discount_now
    rows = [{**r, "single": price + r["solo"], "twin": price + r["shared"],
             "single_now": price + r["solo"] - off, "twin_now": price + r["shared"] - off} for r in rooms if r["rate"]]
    return {"pass": pkg, "off": off, "rows": rows}


def activity_groups(items=None, addons_only=False):
    """Active activities grouped by category, with the lowest add-on price and a cover image per group.
    addons_only=True keeps only what can be bought as a paid add-on."""
    items = list(items if items is not None else Activity.objects.filter(is_active=True))
    if addons_only:
        items = [a for a in items if a.is_addon]
    groups = []
    for key, label in Activity.CATEGORIES:
        rows = [a for a in items if a.category == key]
        if rows:
            prices = [a.price_per_person for a in rows if a.is_addon]
            groups.append({"key": key, "label": label, "blurb": Activity.CATEGORY_BLURB[key], "items": rows,
                           "from": min(prices) if prices else None, "image": rows[0].image})
    return groups


def week_plan(request):
    """The itinerary for the week picked with ?w= (Week 1 by default), plus the list of weeks for the switch."""
    days = list(ItineraryDay.objects.all())
    nums = sorted({d.week for d in days})
    try:
        cur = int(request.GET.get("w", ""))
    except ValueError:
        cur = 0
    if cur not in nums:
        cur = nums[0] if nums else 1
    weeks = []
    for n in nums:
        rows = [d for d in days if d.week == n]
        dates = [d.date for d in rows if d.date]
        weeks.append({"n": n, "on": n == cur, "start": min(dates, default=None), "end": max(dates, default=None)})
    return {"weeks": weeks, "week": next((w for w in weeks if w["on"]), None), "days": [d for d in days if d.week == cur]}


def stay(request):
    # no prices on the Accommodation page (client, 28 Nov 2026): leave out stay questions whose answer quotes one
    faqs = [f for f in FAQ.objects.for_pages().filter(category="stay") if "₹" not in f.answer and "Rs." not in f.answer]
    return render(request, "catalog/stay.html", {"stays": Stay.objects.all(), "rooms": rooms_with_prices(), "faqs": faqs})


def week(request):
    return render(request, "catalog/week.html", week_plan(request))  # Things to carry moved to the FAQ page (30 Nov 2026)
