"""Book Now, in three pages (client, 28 Nov 2026):

  1 · /book/          the pass (Platinum, Gold or Silver): how many passes and which week
  2 · /book/extras/   paid add-ons (accommodation is in every pass since 13 Dec 2026, so it is no longer asked)
  3 · /book/guests/   sign in with an email code, then one details form per pass, then Pay now
      → /book/pay/…   the private payment page (UPI QR or bank transfer + screenshot), see pay_views.py

The choices live in the session as a draft, so Back, refresh and the sign-in detour keep them. Accommodation is the one
exception (client, 1 Dec 2026): it is only ever there because the guest picked it in this visit, so arriving at Book Now
from anywhere else starts with "No accommodation" again (see _fresh_visit)."""
import json
import logging
from urllib.parse import urlencode, urlparse

from django.contrib import messages
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from django.urls import reverse

from catalog.models import Activity, Festival, Package, RoomType
from catalog.views import pass_with_rooms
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


def _fresh_visit(request, d):
    """Arriving at Book Now from outside it (another page, a link, a bookmark, days later): drop any room left in the
    session's draft, so accommodation never shows as added until the guest adds it. Moving between the Book Now pages
    (Back, the step tracker, a refresh of one) keeps it."""
    ref = urlparse(request.META.get("HTTP_REFERER") or "")
    inside = ref.netloc == request.get_host() and ref.path.startswith(reverse("bookings:builder"))
    if not inside and d["room"]:
        d["room"], d["occupancy"] = "", RoomType.SHARED
        _clean_acts(d)
    return d


def _clean_acts(d):
    """Drop add-ons the pass already includes, and extra hotel nights without accommodation."""
    pkg = Package.objects.active().filter(slug=d["package"]).first()
    valid = {a.slug: a for a in Activity.objects.filter(is_active=True, is_addon=True)}
    acts = {}
    for slug, n in d["acts"].items():
        a = valid.get(slug)
        if a and n and not (pkg and pkg.slug in a.included_slugs()) and not (a.room_id and not d["room"]):
            acts[slug] = n
    d["acts"] = acts
    return d


def _batch_problem(draft, user=None):
    """Why this draft can't be booked into its week, or "" when it can. The places held by the guest's own unpaid
    booking for the same pass and week count as free: booking again updates that booking (see _create)."""
    pkg = Package.objects.active().filter(slug=draft["package"]).first()
    if not pkg:
        return "Choose your festival pass."
    if not pkg.needs_batch:
        return ""
    fest = Festival.current()
    batch = next((b for b in (fest.batches() if fest else []) if b["n"] == draft.get("week")), None)
    if not batch:
        return "Choose which week you're coming."
    left = batch["left"]
    if user is not None and user.is_authenticated:
        twin = _unpaid_twin(user, pkg, batch["n"], lock=False)
        left += twin.guests if twin else 0
    if draft["guests"] > left:
        if not left:
            return f"Week {batch['n']} is full. Please choose another week."
        return f"Only {left} place{'s' if left != 1 else ''} left in Week {batch['n']}. Choose fewer passes or another week."
    return ""


def _context(request, step, draft, **extra):
    """Everything the shared template needs: the step, the draft, prices for the live summary."""
    packages = list(Package.objects.active())
    activities = list(Activity.objects.filter(is_active=True, is_addon=True).select_related("room"))
    groups = []
    for key, label in Activity.CATEGORIES:
        rows = [a for a in activities if a.category == key]
        if rows:
            groups.append({"key": key, "label": label, "items": rows})
    fest = Festival.current()
    rooms = list(RoomType.objects.all())
    nights = fest.nights if fest else 6
    pkg = Package.objects.active().filter(slug=draft["package"]).first()
    data = {
        "nights": nights,
        "rooms": {r.slug: {"name": r.name, "rate": r.price_per_night} for r in rooms},
        "balanceDays": fest.balance_due_days if fest else 20,
        "packages": {p.slug: {"name": p.name, "price": p.price_now, "deposit": p.deposit_per_person, "stayDeposit": p.deposit_for(True), "stayOff": p.stay_discount_now,
                              "batch": p.needs_batch, "stay": p.stay_optional} for p in packages},
        "activities": {a.slug: {"name": a.name, "price": a.price_per_person, "unit": a.price_unit, "included": a.included_slugs(),
                                 "night": a.per_night, "room": a.room.slug if a.room_id else ""} for a in activities},
    }
    return {
        "step": step, "draft": draft, "packages": packages, "pkg": pkg, "groups": groups, "data_json": json.dumps(data),
        "rooms": [{"r": r, "shared": r.per_guest(RoomType.SHARED, nights), "solo": r.per_guest(RoomType.SOLO, nights),
                   "shared_night": r.night_rate(RoomType.SHARED)} for r in rooms],
        "nights": nights,
        # the pass guests add a room to: the one picked in step 1, else the first that allows accommodation
        "combo": pass_with_rooms(pkg if pkg and pkg.stay_optional else next((p for p in packages if p.stay_optional), None)),
        "batches": fest.batches() if fest else [],
        "steps": [(1, "Passes"), (2, "Add-ons"), (3, "Your details")],
        **extra,
    }


def _apply_step1(d, data, packages):
    """The pass, how many passes and the week, from step 1's form."""
    slug = data.get("package") or ""
    d["package"] = slug if any(p.slug == slug for p in packages) else (_default_pass(packages).slug if packages else "")
    d["guests"] = _int(data.get("guests"), d["guests"], 1)
    d["week"] = _int(data.get("week"), 0, 0, 99) or None
    return _clean_acts(d)


def _apply_step2(d, data):
    """Accommodation, sharing, add-ons and notes, from step 2's form."""
    pkg = Package.objects.active().filter(slug=d["package"]).first()
    if "acc" in data:  # the step 2 page sends one choice, "<room slug>:<shared|solo>" or "" for none
        room, _, occ = (data.get("acc") or "").partition(":")
    else:
        room, occ = data.get("room") or "", data.get("occupancy")
    d["room"] = room if (pkg and pkg.stay_optional and RoomType.objects.filter(slug=room).exists()) else ""
    d["occupancy"] = occ if occ in (RoomType.SHARED, RoomType.SOLO) else RoomType.SHARED
    d["acts"] = {a.slug: _int(data.get(f"act_{a.slug}"), 0, 0)
                 for a in Activity.objects.filter(is_active=True, is_addon=True) if _int(data.get(f"act_{a.slug}"), 0, 0)}
    d["notes"] = (data.get("notes") or "")[:1000]
    return _clean_acts(d)


@require_POST
def autosave(request):
    """Every change on step 1 or 2 is saved as it happens (28 Nov 2026), so a refresh shows the latest choice
    (e.g. 1 pass), not whatever was last sent with Continue."""
    d = _draft(request)
    step = request.POST.get("step")
    if step == "1":
        _save(request, _apply_step1(d, request.POST, list(Package.objects.active())))
    elif step == "2" and not _batch_problem(d, request.user):
        _save(request, _apply_step2(d, request.POST))
    return HttpResponse(status=204)


def _to_step(name):
    """Redirect to a Book Now step, landing on the form (the step tracker), not the page hero."""
    return redirect(reverse(name) + "#steps")


# ---------------------------------------------------------------- 1 · passes
def builder(request):
    packages = list(Package.objects.active())
    d = _draft(request)
    if request.method == "POST":
        _save(request, _apply_step1(d, request.POST, packages))
        problem = _batch_problem(d, request.user)
        if problem:
            messages.error(request, problem)
            return _to_step("bookings:builder")
        return _to_step("bookings:extras")

    _fresh_visit(request, d)
    # links from around the site can preselect things: ?package= ?guests= ?w= ?add= (never a room: the guest picks it)
    q = request.GET
    if q.get("package") and any(p.slug == q["package"] for p in packages):
        d["package"] = q["package"]
    if q.get("guests"):
        d["guests"] = _int(q["guests"], d["guests"], 1)
    if q.get("w"):
        d["week"] = _int(q["w"], 0, 0, 99) or d["week"]
    if q.get("add"):
        added = Activity.objects.filter(slug=q["add"], is_active=True, is_addon=True).select_related("room").first()
        if added and not added.room_id:  # an extra night needs a room the guest hasn't picked: not from a link
            d["acts"][added.slug] = 1 if added.per_night else d["guests"]
    if not d["package"] and packages:
        d["package"] = _default_pass(packages).slug
    _save(request, d)
    return render(request, "bookings/builder.html", _context(request, 1, d))


# ---------------------------------------------------------------- 2 · add-ons
def extras(request):
    d = _draft(request)
    if _batch_problem(d, request.user):
        return _to_step("bookings:builder")
    if request.method == "POST":
        _save(request, _apply_step2(d, request.POST))
        return _to_step("bookings:guests")
    _save(request, _fresh_visit(request, d))
    return render(request, "bookings/builder.html", _context(request, 2, d))


# ---------------------------------------------------------------- 3 · sign in, guest details, book
def guests(request):
    d = _draft(request)
    if _batch_problem(d, request.user):
        return _to_step("bookings:builder")
    n = d["guests"]
    if not request.user.is_authenticated:
        # step 3 starts with the email sign-in (a 6-digit code); the code page brings the guest back here
        return render(request, "bookings/builder.html", _context(request, 3, d, signin=True, next_url=reverse("bookings:guests") + "#steps"))

    if request.method == "POST":
        formset = guest_formset(n, request.POST)
        problem = _batch_problem(d, request.user)  # places may have gone while this form was open
        if problem:
            messages.error(request, problem)
        elif formset.is_valid():
            booking, created = _create(request.user, _clean_acts(d), [f.cleaned_data for f in formset.forms])
            request.session.pop(DRAFT, None)
            _notify(request, booking, created)
            # Pay now (29 Nov 2026): straight on to the private payment page
            return redirect("bookings:pay_start", ref=booking.ref)
    else:
        u = request.user
        first = {"email": u.email, "name": u.full_name, "phone": u.phone}
        formset = guest_formset(n, initial=[first] + [{} for _ in range(n - 1)])
    return render(request, "bookings/builder.html", _context(request, 3, d, formset=formset))


def _unpaid_twin(user, pkg, week, lock=True):
    """The guest's own unpaid booking for the same pass and week, if one is waiting (no screenshot ever sent).
    Booking again then updates it instead of adding a second lead to the CRM (client, 29 Nov 2026)."""
    qs = Booking.objects.select_for_update() if lock else Booking.objects
    return (qs
            .filter(user=user, package=pkg, week=week, status=Booking.REQUESTED, payment_status=Booking.PAY_PENDING,
                    amount_paid=0, payments__isnull=True)
            .order_by("-created_at").first())


@transaction.atomic
def _create(user, draft, people):
    """The booking from the draft. Returns (booking, created): an unpaid booking for the same pass and week is
    reused (same ref, new details), so the CRM keeps one lead per booking."""
    pkg = Package.objects.active().filter(slug=draft["package"]).first()
    fields = dict(package=pkg, guests=draft["guests"], notes=draft.get("notes", ""),
                  week=draft.get("week") if pkg and pkg.needs_batch else None,
                  package_unit_price=pkg.price_now if pkg else 0, deposit_unit=pkg.deposit_per_person if pkg else 0,
                  room=None, occupancy="", room_nights=0, room_unit_price=0, stay_discount_unit=0)
    b = _unpaid_twin(user, pkg, fields["week"])
    created = b is None
    if created:
        b = Booking.objects.create(user=user, **fields)
    else:
        for k, v in fields.items():
            setattr(b, k, v)
        b.save()
        b.lines.all().delete()
        b.people.all().delete()
    room = RoomType.objects.filter(slug=draft.get("room") or "").first()
    if room and pkg and pkg.stay_optional:
        fest = Festival.current()
        b.room, b.occupancy, b.room_nights = room, draft.get("occupancy") or RoomType.SHARED, fest.nights if fest else 6
        b.room_unit_price = room.per_guest(b.occupancy, b.room_nights)
        b.deposit_unit = pkg.deposit_for(True)  # a higher deposit when accommodation is added, if one is set
        b.stay_discount_unit = pkg.stay_discount_now  # pre-sale: ₹ off each pass booked with accommodation (1 Dec 2026)
        b.save(update_fields=["room", "occupancy", "room_nights", "room_unit_price", "deposit_unit", "stay_discount_unit"])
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
    return b, created


def _notify(request, b, created=True):
    """Booking emails go out in the background (Celery): the guest's confirmation, and the team alert for a new
    booking only (an updated unpaid booking is the same lead)."""
    url = request.build_absolute_uri(reverse("accounts:booking", args=[b.ref]))
    pay_url = request.build_absolute_uri(reverse("bookings:pay_start", args=[b.ref]))
    queue(send_booking_confirmation, b.pk, url, pay_url)
    if created:
        queue(send_team_booking_alert, b.pk)
