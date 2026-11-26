from django.shortcuts import get_object_or_404, render

from .models import FAQ, Activity, Festival, ItineraryDay, Package, PackingGroup, RoomType, Stay

# Room categories at Grand Mumtaz Resorts Gulmarg, with the client's photos and wording only (WhatsApp, 26 Nov 2026).
# Shown in the home Accommodation section and on the Stay page.
ROOMS = [
    # rows of (photo, width, height): each row is shown at one height with every photo uncropped
    {"slug": "premium", "name": "Premium Room", "note": "",
     "rows": [[("img/stay/rooms/premium-1-bathroom.webp", 1080, 797), ("img/stay/rooms/premium-2-wardrobe.webp", 1280, 710)]]},
    {"slug": "executive", "name": "Premium Executive Room", "note": "Bigger in size and Bathtub",
     "rows": [[("img/stay/rooms/executive-1-bedroom.webp", 1080, 594), ("img/stay/rooms/executive-2-bedroom.webp", 1080, 593),
               ("img/stay/rooms/executive-3-bedroom.webp", 1080, 599)],
              [("img/stay/rooms/executive-4-bathtub.webp", 1080, 799), ("img/stay/rooms/executive-5-bathroom.webp", 1080, 709)]]},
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
                    "shared": r.per_guest(RoomType.SHARED, nights) if r else None,
                    "solo": r.per_guest(RoomType.SOLO, nights) if r else None})
    return out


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


def activities(request):
    cat = request.GET.get("c", "")
    valid = dict(Activity.CATEGORIES)
    # add-ons only (client: "Just write the add-ons I shared"); what's included lives in the home page highlight
    items = list(Activity.objects.filter(is_active=True, is_addon=True))
    groups = activity_groups(items)
    return render(request, "catalog/activities.html", {
        "groups": groups, "active": cat if cat in valid else "", "count": len(items),
        "from": min((a.price_per_person for a in items if a.is_addon), default=0),
    })


def activity_detail(request, slug):
    act = get_object_or_404(Activity, slug=slug, is_active=True)
    addons = Activity.objects.filter(is_active=True, is_addon=True).exclude(pk=act.pk)
    related = list(addons.filter(category=act.category)[:3])
    if len(related) < 3:
        related += list(addons.exclude(category=act.category)[: 3 - len(related)])
    return render(request, "catalog/activity_detail.html", {"a": act, "related": related})


def packages(request):
    pk = list(Package.objects.all())
    # every include line across packages, for the comparison table
    rows, seen = [], set()
    for p in pk:
        for item in p.includes_list():
            if item.startswith("Everything in"):
                continue
            if item not in seen:
                seen.add(item)
                rows.append(item)

    def has(p, item):
        # a package's own lines, plus another package's lines when it says "Everything in <that package>"
        return item in p.all_includes()

    table = [{"item": r, "cells": [has(p, r) for p in pk]} for r in rows]
    return render(request, "catalog/packages.html", {
        "packages": pk, "table": table, "pop_index": next((i for i, p in enumerate(pk) if p.is_popular), -1), "faqs": FAQ.objects.for_pages().filter(category="money"),
        "categories": activity_groups(addons_only=True),
    })


def stay(request):
    return render(request, "catalog/stay.html", {"stays": Stay.objects.all(), "rooms": rooms_with_prices(), "faqs": FAQ.objects.for_pages().filter(category="stay"),
                                                 "extra_nights": Activity.objects.filter(is_active=True, is_addon=True, per_night=True)})


def week(request):
    return render(request, "catalog/week.html", {**week_plan(request), "packing": PackingGroup.objects.all()})
