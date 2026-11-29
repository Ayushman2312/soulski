"""The payment page (guest) and the payment review page (sales team). See payments.py for how they stay private."""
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
    """From the guest's account (or right after booking): open a fresh, private payment link for this booking."""
    booking = Booking.objects.filter(ref=ref, user=request.user).first()
    if not booking:
        payments.bad_link(request)
    return redirect("bookings:pay", token=payments.pay_token(request, booking))


@payments.private_page
@login_required
@require_http_methods(["GET", "POST"])
def pay(request, token):
    booking, expired = payments.booking_from_pay_token(request, token)
    if expired:  # for safety links run out after a few hours: open a fresh one for the signed-in owner
        if request.method == "POST":
            messages.info(request, "For your security the payment page was refreshed. Please upload your screenshot again.")
        return redirect("bookings:pay_start", ref=booking.ref)
    options = booking.pay_options()
    form = PaymentForm(request.POST or None, request.FILES or None, options=options)

    if request.method == "POST":
        if not booking.can_pay:
            messages.info(request, "This booking has no payment waiting.")
            return redirect("bookings:pay", token=token)
        if form.data.get("website"):  # honeypot: a person never sees this field
            payments.bad_link(request)
        recent = booking.payments.filter(submitted_at__gte=_hour_ago()).count()
        if recent >= settings.PAYMENT_UPLOADS_PER_HOUR:
            form.add_error(None, "Too many uploads for this booking in the last hour. Please try again later or contact us.")
        elif form.is_valid():
            method = form.cleaned_data["method"] if form.cleaned_data["method"] in ("upi", "bank") else "upi"
            payments.submit(booking, form.cleaned_data["plan"], method, form.cleaned_data["reference"],
                            form.cleaned_data["proof"], payments.client_ip(request), payments.site_base(request))
            messages.success(request, "Thank you. Your payment screenshot is with our team for verification.")
            return redirect("bookings:pay", token=token)

    last = booking.payments.first()
    plans = [{"plan": p, "label": label, "amount": amount, "qr": payments.qr_svg(payments.upi_uri(amount, booking)),
              "uri": payments.upi_uri(amount, booking), "later": booking.balance - amount} for p, label, amount in options]
    bank = settings.PAYMENT_BANK if settings.PAYMENT_BANK.get("account_number") else None
    return render(request, "bookings/pay.html", {
        "b": booking, "form": form, "plans": plans, "last": last, "bank": bank,
        "upi_id": settings.PAYMENT_UPI_ID, "payee": payments.payee_name(), "payee_shown": bool(settings.PAYMENT_PAYEE_NAME),
        "max_mb": settings.PAYMENT_MAX_UPLOAD_MB, "link_hours": settings.PAYMENT_LINK_HOURS,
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
