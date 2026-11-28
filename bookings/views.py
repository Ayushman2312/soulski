"""Book Now, in three pages (client, 28 Nov 2026):

  1 · /book/          the Festival Pass: how many passes and which week
  2 · /book/extras/   accommodation (optional) and paid add-ons
  3 · /book/guests/   sign in with an email code, then one details form per pass, then book

The choices live in the session as a draft, so Back, refresh and the sign-in detour keep them."""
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

from .forms import guest_formset
from .models import Booking, BookingActivity, BookingGuest

log = logging.getLogger(__name__)
DRAFT = "booking_draft"
MAX_GUESTS = 12


def _int(v, default=0, lo=0, hi=MAX_GUESTS):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def _default_pass(packages):
    return next((p for p in packages if p.is_popular), packages[0] if packages else None)


def _draft(request):
    d = dict(request.session.get(DRAFT) or {})
    d.setdefault("package", "")
    d.setdefault("guests", 1)  # one pass to start with (28 Nov 2026)
    d.setdefault("week", None)
    d.setdefault("room", "")
    d.setdefault("occupancy", RoomType.SHARED)
    d.setdefault("acts", {})
    d.setdefault("notes", "")
    return d


def _save(request, d):
    request.session[DRAFT] = d
    request.session.modified = True


def _clean_acts(d):
    """Drop add-ons the pass already includes, and extra hotel nights without accommodation."""
    pkg = Package.objects.filter(slug=d["package"]).first()
    valid = {a.slug: a for a in Activity.objects.filter(is_active=True, is_addon=True)}
    acts = {}
    for slug, n in d["acts"].items():
        a = valid.get(slug)
        if a and n and not (pkg and pkg.slug in a.included_slugs()) and not (a.room_id and not d["room"]):
            acts[slug] = n
    d["acts"] = acts
    return d


def _batch_problem(draft):
    """Why this draft can't be booked into its week, or "" when it can."""
    pkg = Package.objects.filter(slug=draft["package"]).first()
    if not pkg:
        return "Choose your Festival Pass."
    if not pkg.needs_batch:
        return ""
    fest = Festival.current()
    batch = next((b for b in (fest.batches() if fest else []) if b["n"] == draft.get("week")), None)
    if not batch:
        return "Choose which week you're coming."
    if draft["guests"] > batch["left"]:
        if not batch["left"]:
            return f"Week {batch['n']} is full. Please choose another week."
        return f"Only {batch['left']} place{'s' if batch['left'] != 1 else ''} left in Week {batch['n']}. Choose fewer passes or another week."
    return ""


def _context(request, step, draft, **extra):
    """Everything the shared template needs: the step, the draft, prices for the live summary."""
    packages = list(Package.objects.all())
    activities = list(Activity.objects.filter(is_active=True, is_addon=True).select_related("room"))
    groups = []
    for key, label in Activity.CATEGORIES:
        rows = [a for a in activities if a.category == key]
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    fest = Festival.current()
    rooms = list(RoomType.objects.all())
    nights = fest.nights if fest else 6
    data = {
        "nights": nights,
        "rooms": {r.slug: {"name": r.name, "rate": r.price_per_night} for r in rooms},
        "balanceDays": fest.balance_due_days if fest else 20,
        "packages": {p.slug: {"name": p.name, "price": p.price_now, "deposit": p.deposit_per_person, "stayDeposit": p.deposit_for(True),
                              "batch": p.needs_batch, "stay": p.stay_optional} for p in packages},
        "activities": {a.slug: {"name": a.name, "price": a.price_per_person, "unit": a.price_unit, "included": a.included_slugs(),
                                 "night": a.per_night, "room": a.room.slug if a.room_id else ""} for a in activities},
    }
    pkg = Package.objects.filter(slug=draft["package"]).first()
    return {
        "step": step, "draft": draft, "packages": packages, "pkg": pkg, "groups": groups, "data_json": json.dumps(data),
        "rooms": [{"r": r, "shared": r.per_guest(RoomType.SHARED, nights), "solo": r.per_guest(RoomType.SOLO, nights),
                   "shared_night": r.night_rate(RoomType.SHARED)} for r in rooms],
        "room_costs": rooms_with_prices(), "nights": nights,
        "batches": fest.batches() if fest else [],
        "steps": [(1, "Passes"), (2, "Stay & add-ons"), (3, "Your details")],
        **extra,
    }


# ---------------------------------------------------------------- 1 · passes
def builder(request):
    packages = list(Package.objects.all())
    d = _draft(request)
    if request.method == "POST":
        slug = request.POST.get("package") or ""
        d["package"] = slug if any(p.slug == slug for p in packages) else (_default_pass(packages).slug if packages else "")
        d["guests"] = _int(request.POST.get("guests"), d["guests"], 1)
        d["week"] = _int(request.POST.get("week"), 0, 0, 99) or None
        _save(request, _clean_acts(d))
        problem = _batch_problem(d)
        if problem:
            messages.error(request, problem)
            return redirect("bookings:builder")
        return redirect("bookings:extras")

    # links from around the site can preselect things: ?package= ?guests= ?w= ?room= ?occupancy= ?add=
    q = request.GET
    if q.get("package") and any(p.slug == q["package"] for p in packages):
        d["package"] = q["package"]
    if q.get("guests"):
        d["guests"] = _int(q["guests"], d["guests"], 1)
    if q.get("w"):
        d["week"] = _int(q["w"], 0, 0, 99) or d["week"]
    if q.get("room") and RoomType.objects.filter(slug=q["room"]).exists():
        d["room"] = q["room"]
    if q.get("occupancy") in (RoomType.SHARED, RoomType.SOLO):
        d["occupancy"] = q["occupancy"]
    if q.get("add"):
        added = Activity.objects.filter(slug=q["add"], is_active=True, is_addon=True).select_related("room").first()
        if added:
            d["acts"][added.slug] = 1 if added.per_night else d["guests"]
            if added.room_id:  # an extra night needs a stay: start with that room
                d["room"] = d["room"] or added.room.slug
    if not d["package"] and packages:
        d["package"] = _default_pass(packages).slug
    _save(request, d)
    return render(request, "bookings/builder.html", _context(request, 1, d))


# ---------------------------------------------------------------- 2 · accommodation and add-ons
def extras(request):
    d = _draft(request)
    if _batch_problem(d):
        return redirect("bookings:builder")
    pkg = Package.objects.filter(slug=d["package"]).first()
    if request.method == "POST":
        room = request.POST.get("room") or ""
        d["room"] = room if (pkg and pkg.stay_optional and RoomType.objects.filter(slug=room).exists()) else ""
        occ = request.POST.get("occupancy")
        d["occupancy"] = occ if occ in (RoomType.SHARED, RoomType.SOLO) else RoomType.SHARED
        d["acts"] = {a.slug: _int(request.POST.get(f"act_{a.slug}"), 0, 0)
                     for a in Activity.objects.filter(is_active=True, is_addon=True) if _int(request.POST.get(f"act_{a.slug}"), 0, 0)}
        d["notes"] = (request.POST.get("notes") or "")[:1000]
        _save(request, _clean_acts(d))
        return redirect("bookings:guests")
    return render(request, "bookings/builder.html", _context(request, 2, d))


# ---------------------------------------------------------------- 3 · sign in, guest details, book
def guests(request):
    d = _draft(request)
    if _batch_problem(d):
        return redirect("bookings:builder")
    n = d["guests"]
    if not request.user.is_authenticated:
        # step 3 starts with the email sign-in (a 6-digit code); the code page brings the guest back here
        return render(request, "bookings/builder.html", _context(request, 3, d, signin=True, next_url=reverse("bookings:guests")))

    if request.method == "POST":
        formset = guest_formset(n, request.POST)
        problem = _batch_problem(d)  # places may have gone while this form was open
        if problem:
            messages.error(request, problem)
        elif formset.is_valid():
            booking = _create(request.user, _clean_acts(d), [f.cleaned_data for f in formset.forms])
            request.session.pop(DRAFT, None)
            _notify(request, booking)
            messages.success(request, f"Booking {booking.ref} sent. We'll confirm within 24 hours.")
            return redirect("accounts:booking", ref=booking.ref)
    else:
        u = request.user
        first = {"email": u.email, "name": u.full_name, "phone": u.phone}
        formset = guest_formset(n, initial=[first] + [{} for _ in range(n - 1)])
    return render(request, "bookings/builder.html", _context(request, 3, d, formset=formset))


@transaction.atomic
def _create(user, draft, people):
    pkg = Package.objects.filter(slug=draft["package"]).first()
    b = Booking.objects.create(
        user=user, package=pkg, guests=draft["guests"], notes=draft.get("notes", ""),
        week=draft.get("week") if pkg and pkg.needs_batch else None,
        package_unit_price=pkg.price_now if pkg else 0, deposit_unit=pkg.deposit_per_person if pkg else 0,
    )
    room = RoomType.objects.filter(slug=draft.get("room") or "").first()
    if room and pkg and pkg.stay_optional:
        fest = Festival.current()
        b.room, b.occupancy, b.room_nights = room, draft.get("occupancy") or RoomType.SHARED, fest.nights if fest else 6
        b.room_unit_price = room.per_guest(b.occupancy, b.room_nights)
        b.deposit_unit = pkg.deposit_for(True)  # a higher deposit when accommodation is added, if one is set
        b.save(update_fields=["room", "occupancy", "room_nights", "room_unit_price", "deposit_unit"])
    for slug, n in draft["acts"].items():
        act = Activity.objects.filter(slug=slug, is_active=True, is_addon=True).first()
        if act and not (pkg and pkg.slug in act.included_slugs()):
            if act.room_id and not b.room_id:
                continue  # extra hotel nights only come with accommodation
            if act.per_night:  # n is the number of nights, charged for every guest
                unit = act.room.night_rate(b.occupancy) if act.room_id else act.price_per_person
                BookingActivity.objects.create(booking=b, activity=act, people=b.guests, nights=n, unit_price=unit)
            else:
                BookingActivity.objects.create(booking=b, activity=act, people=n, unit_price=act.price_per_person)
    for i, p in enumerate(people, 1):
        BookingGuest.objects.create(booking=b, order=i, **p)
    # first booking: the lead guest's name and number fill an empty profile
    if people and (not user.full_name or not user.phone):
        user.full_name = user.full_name or people[0]["name"]
        user.phone = user.phone or people[0]["phone"]
        user.save(update_fields=["full_name", "phone"])
    return b


def _notify(request, b):
    """Booking emails go out in the background (Celery): the guest's confirmation and the team alert."""
    url = request.build_absolute_uri(reverse("accounts:booking", args=[b.ref]))
    queue(send_booking_confirmation, b.pk, url)
    queue(send_team_booking_alert, b.pk)
