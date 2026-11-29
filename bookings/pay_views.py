"""The payment page (guest) and the payment review page (sales team). See payments.py for how they stay private."""
import time

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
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


def _nothing_due(request, booking):
    if booking.payment_status == Booking.PAY_SUBMITTED:
        messages.info(request, "Your payment screenshot is with our team for verification. We'll email you once it's verified.")
    else:
        messages.info(request, "There's no payment due on this booking right now.")


@payments.private_page
@login_required
@require_http_methods(["GET", "POST"])
def pay(request, token):
    booking, state, expires_at = payments.booking_from_pay_token(request, token)
    if state == payments.EXPIRED:
        messages.info(request, f"For your security, payment links work for {settings.PAYMENT_LINK_MINUTES} minutes. "
                               "Click Pay now to open a new one" + (" and upload your screenshot again." if request.method == "POST" else "."))
        return redirect("accounts:booking", ref=booking.ref)
    if state == payments.USED:  # a screenshot was sent with this link, or nothing is due: the link is switched off
        _nothing_due(request, booking)
        return redirect("accounts:booking", ref=booking.ref)
    options = booking.pay_options()
    form = PaymentForm(request.POST or None, request.FILES or None, options=options)

    if request.method == "POST":
        if form.data.get("website"):  # honeypot: a person never sees this field
            payments.bad_link(request)
        recent = booking.payments.filter(submitted_at__gte=_hour_ago()).count()
        if recent >= settings.PAYMENT_UPLOADS_PER_HOUR:
            form.add_error(None, "Too many uploads for this booking in the last hour. Please try again later or contact us.")
        elif form.is_valid():
            method = form.cleaned_data["method"] if form.cleaned_data["method"] in ("upi", "bank") else "upi"
            payments.submit(booking, form.cleaned_data["plan"], method, form.cleaned_data["reference"],
                            form.cleaned_data["proof"], payments.client_ip(request), payments.site_base(request))
            # the link is now used up; the booking page shows the payment as under review
            messages.success(request, "Thank you. Your payment screenshot is with our team for verification. We'll email you once it's verified.")
            return redirect("accounts:booking", ref=booking.ref)

    last = booking.payments.first()
    plans = [{"plan": p, "label": label, "amount": amount, "qr": payments.qr_svg(payments.upi_uri(amount, booking)),
              "uri": payments.upi_uri(amount, booking)} for p, label, amount in options]
    bank = settings.PAYMENT_BANK if settings.PAYMENT_BANK.get("account_number") else None
    return render(request, "bookings/pay.html", {
        "b": booking, "form": form, "plans": plans, "last": last, "bank": bank,
        "upi_id": settings.PAYMENT_UPI_ID, "payee": payments.payee_name(), "payee_shown": bool(settings.PAYMENT_PAYEE_NAME),
        "max_mb": settings.PAYMENT_MAX_UPLOAD_MB, "link_minutes": settings.PAYMENT_LINK_MINUTES,
        "expires_at": expires_at, "seconds_left": max(0, expires_at - int(time.time())),
    })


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
