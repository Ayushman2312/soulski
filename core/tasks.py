"""Background email jobs (Celery). Every email the site sends goes through here.

Use queue(task, *args): it hands the job to Celery, and if the queue (Redis) is unreachable
it sends the email straight away instead, so a guest never loses a sign-in code.
"""
import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, send_mail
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


def _with_logo(msg):
    """Embed the Social Ski Club logo in the email (cid:ssc-logo), so it shows without loading anything from the web."""
    from email.mime.image import MIMEImage

    path = settings.BASE_DIR / "static" / "img" / "brand" / "logo-cream.png"
    try:
        img = MIMEImage(path.read_bytes(), _subtype="png")
    except OSError:
        log.warning("Email logo not found at %s", path)
        return msg
    img.add_header("Content-ID", "<ssc-logo>")
    img.add_header("Content-Disposition", "inline", filename="social-ski-club.png")
    msg.mixed_subtype = "related"
    msg.attach(img)
    return msg


def _festival():
    from catalog.models import Festival

    return Festival.current()


@shared_task(**RETRY)
def send_otp_email(email, code):
    ctx = {"code": code, "minutes": settings.OTP_TTL_MINUTES, "email": email, "festival": _festival()}
    msg = EmailMultiAlternatives(f"{code} is your SOULSKI sign-in code", render_to_string("emails/otp.txt", ctx),
                                 settings.DEFAULT_FROM_EMAIL, [email])
    msg.attach_alternative(render_to_string("emails/otp.html", ctx), "text/html")
    _with_logo(msg).send()


@shared_task(**RETRY)
def send_booking_confirmation(booking_id, url):
    """The guest's 'booking received' email."""
    from bookings.models import Booking

    b = Booking.objects.select_related("user", "package").get(pk=booking_id)
    ctx = {"b": b, "user": b.user, "festival": _festival(), "url": url}
    msg = EmailMultiAlternatives(f"Your SOULSKI booking {b.ref} is received", render_to_string("emails/booking.txt", ctx),
                                 settings.DEFAULT_FROM_EMAIL, [b.user.email])
    msg.attach_alternative(render_to_string("emails/booking.html", ctx), "text/html")
    msg.send()


@shared_task(**RETRY)
def send_team_booking_alert(booking_id):
    from bookings.models import Booking

    b = Booking.objects.select_related("user", "package").get(pk=booking_id)
    send_mail(f"[SOULSKI] New booking {b.ref}", render_to_string("emails/booking_team.txt", {"b": b, "user": b.user, "festival": _festival()}),
              settings.DEFAULT_FROM_EMAIL, [settings.TEAM_EMAIL])


@shared_task(**RETRY)
def send_contact_email(message_id):
    from .models import ContactMessage

    m = ContactMessage.objects.get(pk=message_id)
    send_mail(f"[SOULSKI] {m.get_topic_display()} from {m.name}", f"{m.message}\n\nFrom: {m.name} <{m.email}> {m.phone}",
              settings.DEFAULT_FROM_EMAIL, [settings.TEAM_EMAIL])
