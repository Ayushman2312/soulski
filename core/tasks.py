"""Background email jobs (Celery). Every email the site sends goes through here.

Use queue(task, *args): it hands the job to Celery, and if the queue (Redis) is unreachable
it sends the email straight away instead, so a guest never loses a sign-in code.

Every HTML email extends templates/emails/_base.html and carries the Social Ski Club logo, embedded by _with_logo.
"""
import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

log = logging.getLogger(__name__)

# retry a failed send (e.g. SMTP hiccup) up to 5 times, waiting 30s, 60s, 120s... up to 10 minutes
RETRY = {"autoretry_for": (Exception,), "retry_backoff": 30, "retry_backoff_max": 600, "max_retries": 5, "acks_late": True}


def queue(task, *args):
    try:
        return task.delay(*args)
    except Exception:  # broker down: don't lose the email
        log.exception("Could not queue %s, sending now instead", task.name)
        return task.apply(args=args)


def _inline_image(msg, data, cid, filename, subtype):
    from email.mime.image import MIMEImage

    img = MIMEImage(data, _subtype=subtype)
    img.add_header("Content-ID", f"<{cid}>")
    img.add_header("Content-Disposition", "inline", filename=filename)
    msg.mixed_subtype = "related"
    msg.attach(img)


def _with_logo(msg):
    """Embed the Social Ski Club logo in the email (cid:ssc-logo), so it shows without loading anything from the web."""
    path = settings.BASE_DIR / "static" / "img" / "brand" / "logo-cream.png"
    try:
        _inline_image(msg, path.read_bytes(), "ssc-logo", "social-ski-club.png", "png")
    except OSError:
        log.warning("Email logo not found at %s", path)
    return msg


def _festival():
    from catalog.models import Festival

    return Festival.current()


def _send(subject, to, template, ctx, text=None, reply_to=None, extra=None):
    """Render emails/<template>.html (+ .txt when there is one), add the logo and send."""
    ctx = {"festival": _festival(), **ctx}
    body = text if text is not None else render_to_string(f"emails/{template}.txt", ctx)
    msg = EmailMultiAlternatives(subject, body, settings.DEFAULT_FROM_EMAIL, to if isinstance(to, list) else [to],
                                 reply_to=reply_to)
    msg.attach_alternative(render_to_string(f"emails/{template}.html", ctx), "text/html")
    _with_logo(msg)
    if extra:
        extra(msg)
    msg.send()


def _booking(booking_id):
    from bookings.models import Booking

    return Booking.objects.select_related("user", "package", "room").get(pk=booking_id)


def _brand(b):
    """Whose name the subject carries: event passes (/pass) aren't part of the festival."""
    return "Social Ski Club" if b.is_pass_order else "SOULSKI"


@shared_task(**RETRY)
def send_otp_email(email, code):
    _send(f"{code} is your SOULSKI sign-in code", email, "otp",
          {"code": code, "minutes": settings.OTP_TTL_MINUTES, "email": email})


@shared_task(**RETRY)
def send_booking_confirmation(booking_id, url, pay_url=None):
    """The guest's 'booking received, complete your payment' email."""
    b = _booking(booking_id)
    _send(f"Your {_brand(b)} booking {b.ref} · complete your payment", b.user.email, "booking",
          {"b": b, "user": b.user, "url": url, "pay_url": pay_url or url})


@shared_task(**RETRY)
def send_team_booking_alert(booking_id):
    b = _booking(booking_id)
    _send(f"[{_brand(b)}] New {'pass order' if b.is_pass_order else 'booking'} {b.ref}", settings.TEAM_EMAIL, "booking_team", {"b": b, "user": b.user},
          reply_to=[b.user.email])


@shared_task(**RETRY)
def send_contact_email(message_id):
    from .models import ContactMessage

    m = ContactMessage.objects.get(pk=message_id)
    _send(f"[SOULSKI] {m.get_topic_display()} from {m.name}", settings.TEAM_EMAIL, "contact_team", {"m": m},
          text=f"{m.message}\n\nFrom: {m.name} <{m.email}> {m.phone}", reply_to=[m.email])


# ---------------------------------------------------------------- payments (29 Nov 2026)
def _proof(p):
    """Adds the payment screenshot to an email, shown in it as cid:payment-proof."""
    def attach(msg):
        with p.proof.open("rb") as f:
            _inline_image(msg, f.read(), "payment-proof", f"{p.booking.ref}-payment.jpg", "jpeg")
    return attach


@shared_task(**RETRY)
def send_payment_for_review(payment_id, email, base):
    """To one sales team address: the screenshot (embedded and attached) with Approve now / Reject links for them alone.
    A /pass order has no such links (client, 28 Dec 2026): the team decides it in the admin."""
    from django.urls import reverse

    from bookings.models import Payment
    from bookings.payments import review_token

    p = Payment.objects.select_related("booking__user", "booking__package").get(pk=payment_id)
    b = p.booking
    lead = b.lead
    ctx = {"p": p, "b": b, "reviewer": email, "days": settings.PAYMENT_REVIEW_DAYS,
           "guest": (lead and lead.name) or b.user.full_name or b.user.email, "phone": (lead and lead.phone) or b.user.phone}
    if not b.is_pass_order:
        url = base + reverse("bookings:review", args=[review_token(p, email)])
        ctx |= {"approve_url": f"{url}?action=approve", "reject_url": f"{url}?action=reject"}

    _send(f"[{_brand(b)}] {'Pass payment' if b.is_pass_order else 'Verify payment'} · {b.ref} · ₹{p.amount:,}", email, "payment_review", ctx,
          reply_to=[b.user.email], extra=_proof(p))


@shared_task(**RETRY)
def send_payment_received(payment_id, base):
    """To the guest who paid for event passes: we have your screenshot, with a copy of it (client, 28 Dec 2026)."""
    from django.urls import reverse

    from bookings.models import Payment

    p = Payment.objects.select_related("booking__user").get(pk=payment_id)
    b = p.booking
    _send(f"We've received your payment screenshot · {b.ref}", b.user.email, "payment_received",
          {"p": p, "b": b, "user": b.user, "url": base + reverse("accounts:booking", args=[b.ref])},
          reply_to=[settings.TEAM_EMAIL], extra=_proof(p))


@shared_task(**RETRY)
def send_payment_approved(payment_id, base):
    from django.urls import reverse

    from bookings.models import Payment

    p = Payment.objects.select_related("booking__user", "booking__package").get(pk=payment_id)
    b = p.booking
    _send(f"Booking {b.ref} confirmed · payment verified", b.user.email, "payment_approved",
          {"p": p, "b": b, "user": b.user, "url": base + reverse("accounts:booking", args=[b.ref])})


@shared_task(**RETRY)
def send_payment_rejected(payment_id, base):
    from django.urls import reverse

    from bookings.models import Payment

    p = Payment.objects.select_related("booking__user", "booking__package").get(pk=payment_id)
    b = p.booking
    _send(f"About your payment for booking {b.ref}", b.user.email, "payment_rejected",
          {"p": p, "b": b, "user": b.user, "url": base + reverse("bookings:pay_start", args=[b.ref])},
          reply_to=[settings.TEAM_EMAIL])


@shared_task(**RETRY)
def send_payment_link(link_id, base):
    """To the guest: a payment link the team sent from the admin (Send payment link, 3 Dec 2026)."""
    from django.urls import reverse

    from bookings.models import PaymentLink
    from bookings.payments import link_token

    link = PaymentLink.objects.select_related("booking__user", "booking__package", "booking__room").get(pk=link_id)
    b = link.booking
    lead = b.lead
    _send(f"Payment link for your {_brand(b)} booking {b.ref} · ₹{link.amount:,}", link.sent_to, "payment_link",
          {"link": link, "b": b, "user": b.user, "name": (lead and lead.name.split()[0]) or b.user.first_name or "there",
           "pay_url": base + reverse("bookings:pay_link", args=[link_token(link)]),
           "booking_url": base + reverse("accounts:booking", args=[b.ref]),
           "after": max(0, b.balance - link.amount), "upi_max": settings.PAYMENT_UPI_MAX,
           "days": settings.PAYMENT_REQUEST_DAYS},
          reply_to=[settings.TEAM_EMAIL])
