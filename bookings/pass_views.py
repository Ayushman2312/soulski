"""The /pass page (client, 28 Dec 2026): event passes, sold apart from the festival passes.

  1 · /pass/          each active EventPass: its image (uploaded in the admin), price and quantity
  2 · /pass/details/  sign in with an email code, then name, number and age for each pass, and the terms of each pass
      → /book/pay/…   the same private payment page as Book Now (UPI QR or bank transfer + screenshot), see pay_views.py

The quantities live in the session, so Back, refresh and the sign-in detour keep them."""
from django.contrib import messages
from django.db import transaction
from django.http import FileResponse, Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_GET

from core.tasks import queue, send_booking_confirmation, send_team_booking_alert

from .forms import PassGuestForm, PassTermsForm, guest_formset
from .models import Booking, BookingGuest, BookingPass, EventPass

DRAFT = "pass_draft"  # {event pass id (as text): quantity}
# A pass has no limit of its own (client, 28 Dec 2026). This is only what one details form can carry (3 fields a guest,
# and Django refuses a form over 1,000 fields); it also stops a made-up number like 999999999 from bringing the site down.
ORDER_MAX = 300
STEPS = [(1, "Passes"), (2, "Your details"), (3, "Payment")]


def _qty(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


def _lines(request):
    """Every pass on sale with the quantity in this visit's draft: [{"p": EventPass, "qty": n, "total": ₹}]."""
    draft = request.session.get(DRAFT) or {}
    out = []
    for p in EventPass.objects.filter(is_active=True):
        qty = _qty(draft.get(str(p.pk)))
        out.append({"p": p, "qty": qty, "total": qty * p.price})
    return out


def _context(step, lines, **extra):
    return {"step": step, "steps": STEPS, "lines": lines, "count": sum(x["qty"] for x in lines),
            "total": sum(x["total"] for x in lines), **extra}


def _to(name):
    return redirect(reverse(name) + "#steps")


# ---------------------------------------------------------------- 1 · passes
def choose(request):
    if request.method == "POST":
        draft = {str(p.pk): _qty(request.POST.get(f"qty_{p.pk}")) for p in EventPass.objects.filter(is_active=True)}
        if sum(draft.values()) > ORDER_MAX:
            messages.error(request, f"To buy more than {ORDER_MAX} passes together, please place more than one order or speak to our team.")
            return _to("passes:choose")
        request.session[DRAFT] = draft
        if not any(draft.values()):
            messages.error(request, "Choose at least one pass to continue.")
            return _to("passes:choose")
        return _to("passes:details")
    return render(request, "bookings/passes.html", _context(1, _lines(request)))


# ---------------------------------------------------------------- 2 · sign in, guest details, terms
def details(request):
    lines = [x for x in _lines(request) if x["qty"]]
    if not lines:
        return _to("passes:choose")
    if not request.user.is_authenticated:
        return render(request, "bookings/passes.html", _context(2, lines, signin=True, next_url=reverse("passes:details") + "#steps"))

    # one form per pass, in the order the passes are listed
    holders = [x["p"] for x in lines for _ in range(x["qty"])]
    terms = PassTermsForm(request.POST or None, passes=[x["p"] for x in lines])
    if request.method == "POST":
        formset = guest_formset(len(holders), request.POST, form=PassGuestForm)
        if all([formset.is_valid(), terms.is_valid()]):
            booking, created = _create(request.user, lines, holders, [f.cleaned_data for f in formset.forms])
            request.session.pop(DRAFT, None)
            url = request.build_absolute_uri(reverse("accounts:booking", args=[booking.ref]))
            pay_url = request.build_absolute_uri(reverse("bookings:pay_start", args=[booking.ref]))
            queue(send_booking_confirmation, booking.pk, url, pay_url)
            if created:
                queue(send_team_booking_alert, booking.pk)
            return redirect("bookings:pay_start", ref=booking.ref)
    else:
        first = {"name": request.user.full_name, "phone": request.user.phone}
        formset = guest_formset(len(holders), form=PassGuestForm, initial=[first] + [{} for _ in holders[1:]])
    return render(request, "bookings/passes.html", _context(
        2, lines, formset=formset, guests=list(zip(formset.forms, holders)),
        terms=[(x["p"], terms[f"terms_{x['p'].pk}"]) for x in lines]))


@transaction.atomic
def _create(user, lines, holders, people):
    """The order. Returns (booking, created): the guest's own unpaid /pass order is updated rather than added again, so
    the CRM keeps one lead (the same rule as Book Now)."""
    b = (Booking.objects.select_for_update()
         .filter(user=user, kind=Booking.PASS, status=Booking.REQUESTED, payment_status=Booking.PAY_PENDING, amount_paid=0, payments__isnull=True)
         .order_by("-created_at").first())
    created = b is None
    if created:
        b = Booking.objects.create(user=user, kind=Booking.PASS, guests=len(people))
    else:
        b.guests = len(people)
        b.save(update_fields=["guests", "updated_at"])
        b.passes.all().delete()
        b.people.all().delete()
    for x in lines:
        BookingPass.objects.create(booking=b, event_pass=x["p"], qty=x["qty"], unit_price=x["p"].price, terms=x["p"].terms)
    for i, (p, person) in enumerate(zip(holders, people), 1):
        BookingGuest.objects.create(booking=b, order=i, event_pass=p, **person)
    if not user.full_name or not user.phone:  # first order: the first guest's name and number fill an empty profile
        user.full_name = user.full_name or people[0]["name"]
        user.phone = user.phone or people[0]["phone"]
        user.save(update_fields=["full_name", "phone"])
    return b, created


# ---------------------------------------------------------------- the images uploaded in the admin
@require_GET
def image(request, name):
    """Only a file that is a pass's current image. Every upload gets a new name, so browsers may keep it for good."""
    p = EventPass.objects.filter(image=name).first()
    if not p:
        raise Http404
    try:
        f = p.image.open("rb")
    except OSError:
        raise Http404
    resp = FileResponse(f, content_type="image/jpeg")
    resp["Cache-Control"] = "public, max-age=31536000, immutable"
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
