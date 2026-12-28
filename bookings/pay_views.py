"""The payment page (guest) and the payment review page (sales team). See payments.py for how they stay private."""
import time

from core.templatetags.soulski import inr
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from . import payments
from .forms import PaymentForm, RejectForm
from .models import Booking, Payment


@login_required
@require_GET
def pay_start(request, ref):
    """Pay now, from the guest's account (or right after booking): a new private payment link for this booking.
    It never creates anything in the CRM: the booking is the same one, only the link is new."""
    booking = Booking.objects.filter(ref=ref, user=request.user).first()
    if not booking:
        payments.bad_link(request)
    if not booking.can_pay:
        _nothing_due(request, booking)
        return redirect("accounts:booking", ref=booking.ref)
    return redirect("bookings:pay", token=payments.pay_token(request, booking))


@payments.private_page
@require_http_methods(["GET", "POST"])
def pay_link(request, token):
    """A payment link the team emailed from the admin: opens a fresh private payment page with its amount chosen.
    Only the booking's owner can use it: signed out, they sign in first and come straight back; signed in with
    another account, they're asked to sign in with the email the link was sent to (no 404, 3 Dec 2026)."""
    link = payments.link_from_token(request, token)
    booking = link.booking
    here = request.path
    if not request.user.is_authenticated:
        return redirect_to_login(here)
    if booking.user_id != request.user.pk:
        if request.method == "POST":  # "Sign in with the right email": sign out, sign in, back to this link
            logout(request)
            return redirect_to_login(here)
        return render(request, "bookings/pay_link_account.html", {"masked": payments.mask_email(link.sent_to or booking.user.email)},
                      status=403)
    if request.method == "POST":
        return redirect(here)
    if not booking.can_pay:
        _nothing_due(request, booking)
        return redirect("accounts:booking", ref=booking.ref)
    if link.used:
        messages.info(request, "This payment link has already been used. You can still pay any amount due from your booking below.")
        return redirect("accounts:booking", ref=booking.ref)
    if link.expired:
        messages.info(request, "This payment link has expired. You can still pay any amount due with Pay now below, or ask our team for a new link.")
        return redirect("accounts:booking", ref=booking.ref)
    return redirect("bookings:pay", token=payments.pay_token(request, booking, link))


def _nothing_due(request, booking):
    if booking.pass_thanks:
        return  # the order page itself says thank you
    if booking.payment_status == Booking.PAY_SUBMITTED:
        messages.info(request, "Your payment screenshot is with our team for verification. We'll email you once it's verified.")
    else:
        messages.info(request, "There's no payment due on this booking right now.")


@payments.private_page
@login_required
@require_http_methods(["GET", "POST"])
def pay(request, token):
    booking, state, expires_at, link = payments.booking_from_pay_token(request, token)
    if state == payments.EXPIRED:
        messages.info(request, f"For your security, payment links work for {settings.PAYMENT_LINK_MINUTES} minutes. "
                               "Click Pay now to open a new one" + (" and upload your screenshot again." if request.method == "POST" else "."))
        return redirect("accounts:booking", ref=booking.ref)
    if state == payments.USED:  # a screenshot was sent with this link, or nothing is due: the link is switched off
        _nothing_due(request, booking)
        return redirect("accounts:booking", ref=booking.ref)
    requested = link.amount if link else 0
    options = booking.pay_options(requested)
    form = PaymentForm(request.POST or None, request.FILES or None, options=options, booking=booking, requested=requested)

    if request.method == "POST":
        if form.data.get("website"):  # honeypot: a person never sees this field
            payments.bad_link(request)
        recent = booking.payments.filter(submitted_at__gte=_hour_ago()).count()
        if recent >= settings.PAYMENT_UPLOADS_PER_HOUR:
            form.add_error(None, "Too many uploads for this booking in the last hour. Please try again later or contact us.")
        elif form.is_valid():
            method = form.cleaned_data["method"] if form.cleaned_data["method"] in ("upi", "bank") else "upi"
            payments.submit(booking, form.cleaned_data["plan"], form.cleaned_data["amount"], method, form.cleaned_data["reference"],
                            form.cleaned_data["proof"], payments.client_ip(request), payments.site_base(request), link=link)
            # the link is now used up; the booking page shows the payment as under review (a /pass order: a thank-you)
            if not booking.is_pass_order:
                messages.success(request, "Thank you. Your payment screenshot is with our team for verification. We'll email you once it's verified.")
            return redirect("accounts:booking", ref=booking.ref)

    last = booking.payments.first()
    plans = []
    for p, label, amount in options:
        upi = payments.upi_allowed(amount)
        uri = payments.upi_uri(amount, booking) if upi else ""
        plans.append({"plan": p, "label": label, "amount": amount, "upi": upi, "uri": uri, "qr": payments.qr_svg(uri) if upi else ""})
    bank = settings.PAYMENT_BANK if settings.PAYMENT_BANK.get("account_number") else None
    chosen = form["plan"].value() or (plans[0]["plan"] if plans else "")
    return render(request, "bookings/pay.html", {
        "b": booking, "form": form, "plans": plans, "last": last, "bank": bank, "link": link, "chosen": chosen,
        "upi_max": settings.PAYMENT_UPI_MAX, "custom_min": booking.custom_min, "token": token,
        "upi_id": settings.PAYMENT_UPI_ID, "payee": payments.payee_name(), "payee_shown": bool(settings.PAYMENT_PAYEE_NAME),
        "max_mb": settings.PAYMENT_MAX_UPLOAD_MB, "link_minutes": settings.PAYMENT_LINK_MINUTES,
        "expires_at": expires_at, "seconds_left": max(0, expires_at - int(time.time())),
    })


@payments.private_page
@login_required
@require_GET
def pay_qr(request, token):
    """The UPI QR and app link for a custom amount typed on the payment page (same private link as the page)."""
    booking, state, _, _ = payments.booking_from_pay_token(request, token)
    if state != payments.OK or booking.is_pass_order:  # event passes are paid in full: no custom amount
        raise Http404
    try:
        amount = int(request.GET.get("amount", ""))
    except ValueError:
        return JsonResponse({"ok": False, "error": "Enter an amount in rupees."}, status=400)
    if not booking.custom_min <= amount <= booking.balance:
        return JsonResponse({"ok": False, "error": f"Enter an amount between {inr(booking.custom_min)} and {inr(booking.balance)}."}, status=400)
    if not payments.upi_allowed(amount):
        return JsonResponse({"ok": True, "upi": False})
    uri = payments.upi_uri(amount, booking)
    return JsonResponse({"ok": True, "upi": True, "uri": uri, "qr": payments.qr_svg(uri)})


def _hour_ago():
    from datetime import timedelta

    from django.utils import timezone

    return timezone.now() - timedelta(hours=1)


@payments.private_page
@require_http_methods(["GET", "POST"])
def review(request, token):
    """Opened from the Approve now / Reject buttons in the sales email. Nothing changes until a button here is pressed."""
    payment, reviewer = payments.payment_from_review_token(request, token)
    action = request.POST.get("decision") or request.GET.get("action") or "approve"
    reject_form = RejectForm(request.POST if action == "reject" and request.method == "POST" else None)
    if request.method == "POST":
        base = payments.site_base(request)
        guest = payment.booking.user.email
        if action == "approve":
            if payments.approve(payment, reviewer, base):
                messages.success(request, f"Payment approved. {guest} has been sent a confirmation email.")
            return redirect("bookings:review", token=token)
        if action == "reject" and reject_form.is_valid():
            if payments.reject(payment, reviewer, reject_form.cleaned_data["reason"], reject_form.cleaned_data["note"], base):
                messages.success(request, f"Payment rejected. {guest} has been emailed the reason.")
            return redirect("bookings:review", token=token)
    payment.refresh_from_db()
    b = payment.booking
    return render(request, "bookings/review.html", {
        "p": payment, "b": b, "token": token, "action": action, "reject_form": reject_form, "reviewer": reviewer,
        "history": b.payments.exclude(pk=payment.pk), "due": b.total,
    })


@payments.private_page
@require_GET
def review_proof(request, token):
    payment, _ = payments.payment_from_review_token(request, token)
    return payments.proof_response(payment)


@payments.private_page
@staff_member_required
@require_GET
def admin_proof(request, pk):
    return payments.proof_response(get_object_or_404(Payment, pk=pk))
