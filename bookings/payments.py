"""Payments by UPI QR or bank transfer, checked by the sales team (29 Nov 2026).

How it stays private:
  * the payment page only opens for the signed-in guest who owns the booking, through a signed link that
    expires after PAYMENT_LINK_MINUTES, only works in the browser session that opened it, and stops working once a
    screenshot is uploaded with it; anyone else gets a 404. A new link comes from the Pay now button in the account
  * the page is never cached, indexed or framed, and sends no Referer to other sites
  * a screenshot must be a real JPEG/PNG/WebP image; it is re-drawn as a fresh JPEG (no hidden data or metadata
    survives) and stored outside the public folders
  * Approve / Reject links in the sales email are signed per recipient, expire (PAYMENT_REVIEW_DAYS), stop working
    once the recipient is removed from Sales team emails, and only act after a button press (a POST), so email
    link scanners can't approve anything by opening the link
  * repeated bad links from one address are refused for an hour
  * a payment link the team emails from the admin (PaymentLink, 3 Dec 2026) is signed, works for
    PAYMENT_REQUEST_DAYS, only for the booking's owner once signed in, and only opens a fresh private page as above

Amounts (3 Dec 2026): the deposit (₹50,000 per Platinum or Gold Pass, ₹30,000 per Silver Pass, 13 Dec 2026) is chosen by default; the guest can also pay the full
balance or a custom amount. UPI takes at most PAYMENT_UPI_MAX (₹1,00,000) per payment, so larger amounts are paid by
bank transfer only. The amount always comes from the booking (or the guest's custom amount checked against it here).
"""
import hashlib
import io
import logging
import secrets
import time
from core.templatetags.soulski import inr
from functools import wraps

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.db import transaction
from django.http import Http404, HttpResponse
from django.utils import timezone

from .models import Booking, Payment, PaymentLink, SalesTeamEmail

log = logging.getLogger(__name__)
PAY_SALT = "soulski.payment-page.v1"
REVIEW_SALT = "soulski.payment-review.v1"
LINK_SALT = "soulski.payment-link.v1"
IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 40_000_000  # a phone screenshot is ~3M; this refuses decompression bombs
BAD_LINKS_PER_HOUR = 20


def client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")) or None


def site_base(request):
    """The site's public address, for links in emails."""
    return settings.SITE_URL or request.build_absolute_uri("/").rstrip("/")


# ---------------------------------------------------------------- abuse guard
def _bad_key(request):
    return f"pay-bad:{client_ip(request)}"


def guard(request):
    """Refuse an address that has tried too many bad links this hour."""
    if (cache.get(_bad_key(request)) or 0) >= BAD_LINKS_PER_HOUR:
        raise Http404


def bad_link(request):
    key = _bad_key(request)
    cache.add(key, 0, 3600)
    try:
        cache.incr(key)
    except ValueError:
        cache.set(key, 1, 3600)
    log.warning("Bad payment link from %s: %s", client_ip(request), request.path[:80])
    raise Http404


def private_page(view):
    """Headers for the payment and review pages: not cached, not indexed, not framed, no Referer sent to other sites."""
    @wraps(view)
    def wrapped(request, *a, **kw):
        response = view(request, *a, **kw)
        response["Cache-Control"] = "no-store, no-cache, must-revalidate, private, max-age=0"
        response["Pragma"] = "no-cache"
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive, nosnippet"
        response["Referrer-Policy"] = "same-origin"  # nothing to other sites; "no-referrer" would make browsers send Origin: null and fail CSRF
        response["X-Frame-Options"] = "DENY"
        response["X-Content-Type-Options"] = "nosniff"
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
        response["Content-Security-Policy"] = "frame-ancestors 'none'; form-action 'self'; base-uri 'self'; object-src 'none'"
        return response
    return wrapped


# ---------------------------------------------------------------- signed links
def _session_tag(request):
    key = request.session.session_key or ""
    return hashlib.sha256(f"{key}:{settings.SECRET_KEY}".encode()).hexdigest()[:16]


def pay_token(request, booking, link=None):
    """A payment link for one visit: it works for PAYMENT_LINK_MINUTES, in this browser session only, and stops
    working once a screenshot is uploaded with it ("n" = payments sent so far). A new one comes from the account.
    "l" = the emailed PaymentLink it was opened from, whose amount is then chosen by default."""
    if not request.session.session_key:
        request.session.save()
    data = {"b": booking.pk, "u": request.user.pk, "s": _session_tag(request), "n": booking.payments.count(), "t": int(time.time()),
            "r": secrets.token_hex(4)}  # every Pay now gives a different link
    if link:
        data["l"] = link.pk
    return signing.dumps(data, salt=PAY_SALT, compress=True)


OK, EXPIRED, USED = "ok", "expired", "used"


def booking_from_pay_token(request, token):
    """(booking, state, expires_at, link) for a payment link. Only its owner, in the browser session that opened it, gets
    past here (anyone else: 404). state is EXPIRED after PAYMENT_LINK_MINUTES and USED once a screenshot was sent
    with it or nothing is due any more: the guest then opens a new link from their account."""
    guard(request)
    state = OK
    try:
        data = signing.loads(token, salt=PAY_SALT, max_age=settings.PAYMENT_LINK_MINUTES * 60)
    except signing.SignatureExpired:
        data, state = signing.loads(token, salt=PAY_SALT), EXPIRED  # still signed by us, just old
    except signing.BadSignature:
        bad_link(request)
    if data.get("u") != request.user.pk or data.get("s") != _session_tag(request):
        bad_link(request)
    booking = Booking.objects.filter(pk=data.get("b"), user=request.user).select_related("package", "room").first()
    if not booking:
        bad_link(request)
    if state == OK and (data.get("n") != booking.payments.count() or not booking.can_pay):
        state = USED
    link = None
    if data.get("l"):
        link = PaymentLink.objects.filter(pk=data["l"], booking=booking).first()
        if link and not link.is_open:
            link = None  # expired or already paid: the page falls back to the usual amounts
    return booking, state, int(data.get("t", 0)) + settings.PAYMENT_LINK_MINUTES * 60, link


# ---------------------------------------------------------------- payment links emailed from the admin
def link_token(link):
    return signing.dumps({"l": link.pk, "b": link.booking_id}, salt=LINK_SALT, compress=True)


def link_from_token(request, token):
    """The PaymentLink for a link from the guest's email; 404 if forged or for another booking. Who may use it (only
    the booking's owner, signed in), expiry and use are checked by the caller, so the guest gets a clear message."""
    guard(request)
    try:
        data = signing.loads(token, salt=LINK_SALT)
    except signing.BadSignature:
        bad_link(request)
    link = PaymentLink.objects.filter(pk=data.get("l"), booking_id=data.get("b")).select_related("booking__user").first()
    if not link:
        bad_link(request)
    return link


def mask_email(email):
    """as****@gmail.com: enough for the guest to recognise their address, not enough to give it away."""
    name, _, domain = (email or "").partition("@")
    return f"{name[:2]}{'*' * max(3, len(name) - 2)}@{domain}" if domain else "your email address"


class CannotSend(ValueError):
    pass


def create_link(booking, amount, note, by, base):
    """Make a PaymentLink for `amount` and email it to the booking's account address. Raises CannotSend."""
    from datetime import timedelta

    from core.tasks import send_payment_link

    booking = Booking.objects.select_related("user").get(pk=booking.pk)
    if booking.status == Booking.CANCELLED:
        raise CannotSend("This booking is cancelled.")
    if booking.payment_status == Booking.PAY_SUBMITTED:
        raise CannotSend("A payment for this booking is awaiting verification. Approve or reject it first.")
    if booking.balance <= 0:
        raise CannotSend("Nothing is left to pay on this booking.")
    if not isinstance(amount, int) or amount < 1 or amount > booking.balance:
        raise CannotSend(f"Enter an amount between ₹1 and the balance of {inr(booking.balance)}.")
    if not booking.user.email:
        raise CannotSend("This booking's account has no email address.")
    with transaction.atomic():
        link = PaymentLink.objects.create(booking=booking, amount=amount, note=(note or "").strip()[:400], sent_to=booking.user.email,
                                          sent_by=by or "", expires_at=timezone.now() + timedelta(days=settings.PAYMENT_REQUEST_DAYS))
        _queue_after_commit(send_payment_link, link.pk, base)
    return link


# ---------------------------------------------------------------- amounts
def upi_allowed(amount):
    return 0 < amount <= settings.PAYMENT_UPI_MAX


def resolve_amount(booking, plan, custom, requested=0):
    """The amount for the plan the guest chose, checked against the booking. None if it isn't allowed."""
    if plan == Payment.CUSTOM:
        lo, hi = booking.custom_min, booking.balance
        return custom if isinstance(custom, int) and hi > 0 and lo <= custom <= hi else None
    return dict((p, a) for p, _, a in booking.pay_options(requested)).get(plan)


def review_token(payment, email):
    return signing.dumps({"p": payment.pk, "e": email.lower()}, salt=REVIEW_SALT, compress=True)


def payment_from_review_token(request, token):
    """(payment, reviewer email) for a link from a sales email; 404 if forged, expired or the reviewer was removed."""
    guard(request)
    try:
        data = signing.loads(token, salt=REVIEW_SALT, max_age=settings.PAYMENT_REVIEW_DAYS * 86400)
    except signing.BadSignature:  # includes SignatureExpired
        bad_link(request)
    email = data.get("e", "")
    if email not in {e.lower() for e in SalesTeamEmail.recipients()}:
        bad_link(request)
    payment = Payment.objects.filter(pk=data.get("p")).select_related("booking__user", "booking__package", "booking__room").first()
    if not payment:
        bad_link(request)
    return payment, email


# ---------------------------------------------------------------- UPI QR
def payee_name():
    """The name shown in the UPI app. Set PAYMENT_PAYEE_NAME to the account's registered name to show it on the page too."""
    if settings.PAYMENT_PAYEE_NAME:
        return settings.PAYMENT_PAYEE_NAME
    from catalog.models import Festival

    fest = Festival.current()
    return (fest and fest.organiser) or "Social Ski Club"


def upi_uri(amount, booking):
    from urllib.parse import quote

    params = {"pa": settings.PAYMENT_UPI_ID, "pn": payee_name(), "am": f"{amount:.2f}", "cu": "INR",
              "tn": f"{'PASS' if booking.is_pass_order else 'SOULSKI'} {booking.ref}"}
    return "upi://pay?" + "&".join(f"{k}={quote(str(v), safe='@.')}" for k, v in params.items())


def qr_svg(data):
    """An inline SVG QR code in the site's pine green; high error correction leaves room for the logo in the middle."""
    import segno

    qr = segno.make(data, error="h", micro=False)
    return qr.svg_inline(scale=1, border=0, dark="#12261F", light=None, omitsize=True)


# ---------------------------------------------------------------- screenshot
class BadImage(ValueError):
    pass


def clean_screenshot(upload):
    """The payment screenshot as a fresh JPEG, or BadImage."""
    return redraw(upload, "screenshot")


def redraw(upload, what, check=None, quality=86):
    """Check the upload is a real image and re-draw it as a fresh JPEG (max 2000px): nothing but pixels survive.
    what: the word used in the messages; check(width, height) may raise BadImage for a wrong size."""
    from PIL import Image, ImageOps, UnidentifiedImageError

    limit = settings.PAYMENT_MAX_UPLOAD_MB * 1024 * 1024
    if not upload or upload.size > limit:
        raise BadImage(f"Please upload an image under {settings.PAYMENT_MAX_UPLOAD_MB} MB.")
    try:
        upload.seek(0)
        with Image.open(upload) as probe:
            fmt = probe.format
            if fmt not in IMAGE_FORMATS:
                raise BadImage(f"Please upload a JPG, PNG or WebP {what}.")
            if probe.width * probe.height > MAX_PIXELS:
                raise BadImage(f"That image is too large. Please upload a normal {what}.")
            probe.verify()
        upload.seek(0)
        with Image.open(upload) as img:
            img.load()
            img = ImageOps.exif_transpose(img)
            if check:
                check(*img.size)
            if img.mode not in ("RGB", "L"):
                bg = Image.new("RGB", img.size, (255, 255, 255))
                rgba = img.convert("RGBA")
                bg.paste(rgba, mask=rgba.split()[-1])
                img = bg
            img = img.convert("RGB")
            img.thumbnail((2000, 2000))
            out = io.BytesIO()
            img.save(out, "JPEG", quality=quality, optimize=True)
    except BadImage:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise BadImage(f"That file isn't a readable image. Please upload a JPG, PNG or WebP {what}.")
    return ContentFile(out.getvalue(), name="proof.jpg")


def proof_response(payment):
    try:
        f = payment.proof.open("rb")
        data = f.read()
        f.close()
    except (OSError, ValueError):
        raise Http404
    resp = HttpResponse(data, content_type="image/jpeg")
    resp["Content-Disposition"] = f'inline; filename="{payment.booking.ref}-payment.jpg"'
    return resp


# ---------------------------------------------------------------- the team's decision
def _queue_after_commit(task, *args):
    from core.tasks import queue

    transaction.on_commit(lambda: queue(task, *args))


@transaction.atomic
def submit(booking, plan, amount, method, reference, image, ip, base, link=None):
    """Record the guest's payment and email it to every sales team address. Returns the Payment.
    The amount was checked by resolve_amount; above the UPI limit it can only have been a bank transfer."""
    from core.tasks import send_payment_for_review, send_payment_received

    booking = Booking.objects.select_for_update().get(pk=booking.pk)
    amount = min(int(amount), booking.balance)
    if not upi_allowed(amount):
        method = Payment.BANK
    payment = Payment(booking=booking, amount=amount, plan=plan, method=method, reference=reference[:64], ip=ip, link=link)
    payment.proof.save("proof.jpg", image, save=False)
    payment.save()
    booking.payment_status = Booking.PAY_SUBMITTED
    booking.save(update_fields=["payment_status", "updated_at"])
    for email in SalesTeamEmail.recipients():
        _queue_after_commit(send_payment_for_review, payment.pk, email, base)
    if booking.is_pass_order:  # /pass: the guest gets a copy of what they sent too (client, 28 Dec 2026)
        _queue_after_commit(send_payment_received, payment.pk, base)
    return payment


@transaction.atomic
def approve(payment, by, base):
    """Mark the payment verified, update the booking and email the guest. False if it was already decided."""
    from core.tasks import send_payment_approved

    p = Payment.objects.select_for_update().get(pk=payment.pk)
    if p.status != Payment.SUBMITTED:
        return False
    p.status, p.reviewed_at, p.reviewed_by = Payment.APPROVED, timezone.now(), by
    p.save(update_fields=["status", "reviewed_at", "reviewed_by"])
    b = Booking.objects.select_for_update().get(pk=p.booking_id)
    b.amount_paid += p.amount
    b.payment_status = Booking.PAY_APPROVED
    b.status = Booking.PAID if b.amount_paid >= b.total else Booking.DEPOSIT_PAID
    b.save(update_fields=["amount_paid", "payment_status", "status", "updated_at"])
    _queue_after_commit(send_payment_approved, p.pk, base)
    return True


@transaction.atomic
def reject(payment, by, reason, note, base):
    """Mark the payment not verified and email the guest why. False if it was already decided."""
    from core.tasks import send_payment_rejected

    p = Payment.objects.select_for_update().get(pk=payment.pk)
    if p.status != Payment.SUBMITTED:
        return False
    p.status, p.reviewed_at, p.reviewed_by = Payment.REJECTED, timezone.now(), by
    p.reason, p.note = reason if reason in dict(Payment.REASONS) else "not_received", (note or "")[:400]
    p.save(update_fields=["status", "reviewed_at", "reviewed_by", "reason", "note"])
    b = Booking.objects.select_for_update().get(pk=p.booking_id)
    b.payment_status = Booking.PAY_REJECTED
    b.save(update_fields=["payment_status", "updated_at"])
    _queue_after_commit(send_payment_rejected, p.pk, base)
    return True
