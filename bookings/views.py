"""Booking builder: pick a package (optional), accommodation (Festival Pass only), guests and any paid activities, then send the request.

Guests who aren't signed in can build the booking first; on submit they sign in
with an email code and the draft is restored from the session."""
import json
import logging
from urllib.parse import urlencode

from django.contrib import messages
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse

from catalog.models import Activity, Festival, Package, RoomType
from catalog.views import rooms_with_prices
from core.tasks import queue, send_booking_confirmation, send_team_booking_alert

from .models import Booking, BookingActivity

log = logging.getLogger(__name__)
DRAFT = "booking_draft"
MAX_GUESTS = 12


def _int(v, default=0, lo=0, hi=MAX_GUESTS):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _parse(data):
    """Turn POST/session data into a clean draft dict."""
    pkg = data.get("package") or ""
    draft = {"package": pkg if Package.objects.filter(slug=pkg).exists() else "",
             "guests": _int(data.get("guests"), 2, 1), "notes": (data.get("notes") or "")[:1000], "acts": {},
             "week": _int(data.get("week"), 0, 0, 99) or None}
    # accommodation: only on a pass that allows it (the Festival Pass); twin sharing unless solo is chosen
    pkg_obj = Package.objects.filter(slug=draft["package"]).first()
    room = data.get("room") or ""
    draft["room"] = room if (pkg_obj and pkg_obj.stay_optional and RoomType.objects.filter(slug=room).exists()) else ""
    draft["occupancy"] = data.get("occupancy") if data.get("occupancy") in (RoomType.SHARED, RoomType.SOLO) else RoomType.SHARED
    for a in Activity.objects.filter(is_active=True, is_addon=True):
        n = _int(data.get(f"act_{a.slug}"), 0, 0)
        if a.room_id and not draft["room"]:
            continue  # extra hotel nights only come with accommodation
        if n and draft["package"] not in a.included_slugs():
            draft["acts"][a.slug] = n
    return draft


def _batch_problem(draft):
    """Why this draft can't be booked into its week, or "" when it can."""
    pkg = Package.objects.filter(slug=draft["package"]).first()
    if not pkg or not pkg.needs_batch:
        return ""
    fest = Festival.current()
    batch = next((b for b in (fest.batches() if fest else []) if b["n"] == draft.get("week")), None)
    if not batch:
        return "Choose which week you're coming."
    if draft["guests"] > batch["left"]:
        if not batch["left"]:
            return f"Week {batch['n']} is full. Please choose another week."
        return f"Only {batch['left']} place{'s' if batch['left'] != 1 else ''} left in Week {batch['n']}. Reduce the guests or choose another week."
    return ""


def builder(request):
    packages = list(Package.objects.all())
    activities = list(Activity.objects.filter(is_active=True, is_addon=True).select_related("room"))

    if request.method == "POST":
        draft = _parse(request.POST)
        problem = _batch_problem(draft)
        if not draft["package"] and not draft["acts"]:
            messages.error(request, "Choose a pass or at least one activity to continue.")
        elif problem:
            messages.error(request, problem)
        elif not request.user.is_authenticated:
            request.session[DRAFT] = draft
            messages.info(request, "Sign in with your email to send this booking. It takes 30 seconds.")
            return redirect(f"{reverse('accounts:login')}?{urlencode({'next': reverse('bookings:builder') + '?resume=1'})}")
        else:
            booking = _create(request.user, draft)
            request.session.pop(DRAFT, None)
            _notify(request, booking)
            messages.success(request, f"Booking {booking.ref} sent. We'll confirm within 24 hours.")
            return redirect("accounts:booking", ref=booking.ref)
    else:
        draft = request.session.get(DRAFT) if request.GET.get("resume") else None
        if not draft:
            draft = {"package": request.GET.get("package", ""), "guests": _int(request.GET.get("guests"), 2, 1), "notes": "", "acts": {},
                     "week": _int(request.GET.get("w"), 0, 0, 99) or None, "room": request.GET.get("room", ""),
                     "occupancy": request.GET.get("occupancy") or RoomType.SHARED}
            if request.GET.get("add"):
                draft["acts"][request.GET["add"]] = draft["guests"]
                added = Activity.objects.filter(slug=request.GET["add"]).select_related("room").first()
                if added and added.room_id:  # an extra night needs a stay: start from the pass that allows one, with that room
                    stay_pass = next((p for p in packages if p.stay_optional), None)
                    draft["package"] = draft["package"] or (stay_pass.slug if stay_pass else "")
                    draft["room"] = draft["room"] or added.room.slug
                    draft["acts"][added.slug] = 1
            if not draft["package"] and not request.GET.get("add"):
                popular = next((p for p in packages if p.is_popular), None)
                draft["package"] = popular.slug if popular else ""

    groups = []
    for key, label in Activity.CATEGORIES:
        rows = [a for a in activities if a.category == key]
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    fest = Festival.current()
    rooms = list(RoomType.objects.all())
    nights = fest.nights if fest else 6
    draft.setdefault("room", "")
    draft.setdefault("occupancy", RoomType.SHARED)
    data = {
        "nights": nights,
        "rooms": {r.slug: {"name": r.name, "rate": r.price_per_night} for r in rooms},
        "balanceDays": fest.balance_due_days if fest else 20,
        "packages": {p.slug: {"name": p.name, "price": p.price_now, "deposit": p.deposit_per_person, "stayDeposit": p.deposit_for(True),
                              "batch": p.needs_batch,
                              "stay": p.stay_optional} for p in packages},
        "activities": {a.slug: {"name": a.name, "price": a.price_per_person, "unit": a.price_unit, "included": a.included_slugs(),
                                 "night": a.per_night, "room": a.room.slug if a.room_id else ""}
                       for a in activities},
    }
    return render(request, "bookings/builder.html", {
        "packages": packages, "groups": groups, "draft": draft, "data_json": json.dumps(data),
        "rooms": [{"r": r, "shared": r.per_guest(RoomType.SHARED, nights), "solo": r.per_guest(RoomType.SOLO, nights),
                   "shared_night": r.night_rate(RoomType.SHARED)} for r in rooms], "nights": nights,
        "batches": fest.batches() if fest else [],
        "room_costs": rooms_with_prices(),  # the client's room cost table, shown in the accommodation step
        "resume": bool(request.GET.get("resume")) and request.user.is_authenticated,
    })


@transaction.atomic
def _create(user, draft):
    pkg = Package.objects.filter(slug=draft["package"]).first()
    b = Booking.objects.create(
        user=user, package=pkg, guests=draft["guests"], notes=draft["notes"],
        week=draft.get("week") if pkg and pkg.needs_batch else None,
        package_unit_price=pkg.price_now if pkg else 0, deposit_unit=pkg.deposit_per_person if pkg else 0,
    )
    room = RoomType.objects.filter(slug=draft.get("room") or "").first()
    if room and pkg and pkg.stay_optional:
        fest = Festival.current()
        b.room, b.occupancy, b.room_nights = room, draft.get("occupancy") or RoomType.SHARED, fest.nights if fest else 6
        b.room_unit_price = room.per_guest(b.occupancy, b.room_nights)
        b.deposit_unit = pkg.deposit_for(True)  # a higher deposit when accommodation is added
        b.save(update_fields=["room", "occupancy", "room_nights", "room_unit_price", "deposit_unit"])
    for slug, n in draft["acts"].items():
        act = Activity.objects.filter(slug=slug, is_active=True, is_addon=True).first()
        if act and not (pkg and pkg.slug in act.included_slugs()):
            if act.room_id and not b.room_id:
                continue  # extra hotel nights only come with accommodation
            if act.per_night:  # n is the number of nights, charged for every guest
                # a room night: half the room rate per guest when sharing, the whole rate when solo (the booking's choice)
                unit = act.room.night_rate(b.occupancy) if act.room_id else act.price_per_person
                BookingActivity.objects.create(booking=b, activity=act, people=b.guests, nights=n, unit_price=unit)
            else:
                BookingActivity.objects.create(booking=b, activity=act, people=n, unit_price=act.price_per_person)
    return b


def _notify(request, b):
    """Booking emails go out in the background (Celery): the guest's confirmation and the team alert."""
    url = request.build_absolute_uri(reverse("accounts:booking", args=[b.ref]))
    queue(send_booking_confirmation, b.pk, url)
    queue(send_team_booking_alert, b.pk)
