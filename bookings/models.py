"""A booking: package + guests + optional accommodation (room, sharing or solo) + paid activity add-ons.

Payment (29 Nov 2026): the guest pays by UPI QR or bank transfer on a private payment page and uploads a
screenshot (a Payment). The sales team approves or rejects it from the email they get; Booking.payment_status
mirrors the latest outcome so the CRM can filter on it.

Event passes (28 Dec 2026): the /pass page sells its own passes (EventPass, set up in the admin), nothing to do with the
festival passes. Such an order is a Booking of kind "pass": no festival pass, week or add-ons, one BookingPass line per
pass type. It uses the same payment page, sales team review and CRM; the guest pays the full amount."""
import os
import secrets

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MinValueValidator
from django.db import models

from catalog.models import Activity, ItineraryDay, Package, RoomType
from core.dates import span


def new_ref():
    return "SSK-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))


class Booking(models.Model):
    REQUESTED, CONFIRMED, DEPOSIT_PAID, PAID, CANCELLED = "requested", "confirmed", "deposit_paid", "paid", "cancelled"
    STATUSES = [(REQUESTED, "Requested"), (CONFIRMED, "Confirmed · awaiting deposit"), (DEPOSIT_PAID, "Deposit paid"), (PAID, "Paid in full"), (CANCELLED, "Cancelled")]
    STEP = {REQUESTED: 1, CONFIRMED: 2, DEPOSIT_PAID: 3, PAID: 4, CANCELLED: 0}
    PAY_PENDING, PAY_SUBMITTED, PAY_APPROVED, PAY_REJECTED = "pending", "submitted", "approved", "rejected"
    PAYMENT_STATUSES = [(PAY_PENDING, "Pending"), (PAY_SUBMITTED, "Awaiting verification"), (PAY_APPROVED, "Approved"), (PAY_REJECTED, "Rejected")]
    WEBSITE, OFFLINE = "website", "offline"
    SOURCES = [(WEBSITE, "Website"), (OFFLINE, "Offline / imported")]
    FESTIVAL, PASS = "festival", "pass"
    KINDS = [(FESTIVAL, "Festival booking"), (PASS, "Event pass order (/pass)")]

    ref = models.CharField(max_length=12, unique=True, default=new_ref, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    kind = models.CharField("Type", max_length=10, choices=KINDS, default=FESTIVAL, db_index=True)
    package = models.ForeignKey(Package, on_delete=models.PROTECT, null=True, blank=True)
    guests = models.PositiveSmallIntegerField(default=1)
    week = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Batch (festival week) the guests are coming for")
    package_unit_price = models.PositiveIntegerField(default=0)
    deposit_unit = models.PositiveIntegerField(default=0)
    room = models.ForeignKey(RoomType, on_delete=models.PROTECT, null=True, blank=True, help_text="Accommodation added to the pass, if any")
    occupancy = models.CharField(max_length=10, choices=RoomType.OCCUPANCY, blank=True)
    room_nights = models.PositiveSmallIntegerField(default=0)
    room_unit_price = models.PositiveIntegerField(default=0, help_text="INR per guest for the whole stay")
    stay_discount_unit = models.PositiveIntegerField(
        default=0, help_text="INR off each pass for booking it with accommodation (pre-sale), fixed when the booking is made")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=REQUESTED)
    payment_status = models.CharField(max_length=12, choices=PAYMENT_STATUSES, default=PAY_PENDING, db_index=True,
                                      help_text="Pending: details filled in, no payment sent yet")
    amount_paid = models.PositiveIntegerField("Amount paid (₹)", default=0, help_text="Verified payments, in INR")
    source = models.CharField(max_length=10, choices=SOURCES, default=WEBSITE)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.ref} · {self.user}"

    @property
    def package_total(self):
        return self.package_unit_price * self.guests

    @property
    def room_total(self):
        return self.room_unit_price * self.guests if self.room_id else 0

    @property
    def stay_discount_total(self):
        """The pre-sale discount for booking the pass with accommodation, for every guest (0 without a room)."""
        return self.stay_discount_unit * self.guests if self.room_id else 0

    @property
    def room_label(self):
        """e.g. "Premium Room · twin sharing"."""
        if not self.room_id:
            return ""
        return f"{self.room.name} · {'twin sharing' if self.occupancy == RoomType.SHARED else 'single room'}"

    @property
    def room_night_rate(self):
        return self.room_unit_price // self.room_nights if self.room_nights else 0

    @property
    def activities_total(self):
        return sum(line.line_total for line in self.lines.all())

    @property
    def is_pass_order(self):
        """Bought on /pass: event passes only, paid in full."""
        return self.kind == self.PASS

    @property
    def pass_thanks(self):
        """A /pass order whose screenshot is in: the guest only sees a thank-you, never a waiting or verifying status
        (client, 28 Dec 2026). The team still sees 'Awaiting verification' in the admin."""
        return self.is_pass_order and self.payment_status == self.PAY_SUBMITTED and self.status != self.CANCELLED

    @property
    def passes_total(self):
        return sum(line.line_total for line in self.passes.all()) if self.is_pass_order else 0

    @property
    def items_label(self):
        """What was booked, in a few words: "Gold Pass × 2", or "Day Pass × 2, Night Pass × 1" for a /pass order."""
        if self.is_pass_order:
            return ", ".join(f"{line.event_pass.name} × {line.qty}" for line in self.passes.all()) or "Event passes"
        return f"{self.package.name if self.package else 'Activities only'} × {self.guests}"

    @property
    def total(self):
        return self.package_total + self.room_total + self.activities_total + self.passes_total - self.stay_discount_total

    @property
    def deposit_total(self):
        return self.deposit_unit * self.guests

    @property
    def week_label(self):
        if not self.week:
            return ""
        dates = list(ItineraryDay.objects.filter(week=self.week).exclude(date=None).values_list("date", flat=True))
        if not dates:
            return f"Week {self.week}"
        a, b = min(dates), max(dates)
        return f"Week {self.week} · {span(a, b, year=True)}"

    @property
    def step(self):
        return self.STEP.get(self.status, 1)

    @property
    def balance(self):
        return max(0, self.total - self.amount_paid)

    @property
    def lead(self):
        """The lead guest (guest 1), if the details are in."""
        return self.people.first()

    @property
    def deposit_due(self):
        """The part of the deposit still to pay. The website only ever takes the deposit (client, 29 Nov 2026);
        the balance is arranged with the team. A booking with no deposit set treats its total as the deposit."""
        deposit = min(self.deposit_total or self.total, self.total)
        return max(0, deposit - self.amount_paid)

    @property
    def can_pay(self):
        """The guest can open the payment page: nothing under review, something still to pay, not cancelled.
        Since 3 Dec 2026 the guest can pay the deposit, the full amount or any amount of their choice online."""
        return self.status != self.CANCELLED and self.payment_status != self.PAY_SUBMITTED and self.balance > 0

    @property
    def custom_min(self):
        """The smallest custom amount the guest can pay (never more than what is left)."""
        return min(settings.PAYMENT_MIN_CUSTOM, self.balance)

    def pay_options(self, requested=0):
        """The fixed amounts the guest can pay now: [(plan, label, amount)], the default first. A custom amount
        (Payment.CUSTOM, between custom_min and the balance) is always offered as well while something is due.
          * requested: the amount in a payment link the team emailed from the admin (shown first, as the default)
          * the deposit still due (₹30,000 per Festival Pass), while it is less than the balance
          * the full balance"""
        bal = self.balance
        if bal <= 0:
            return []
        opts = []
        if requested and 0 < requested < bal:
            opts.append((Payment.REQUEST, "Requested amount", requested))
        if 0 < self.deposit_due < bal and self.deposit_due != requested:
            opts.append((Payment.DEPOSIT, "Deposit", self.deposit_due))
        opts.append((Payment.FULL, "Full amount" if not self.amount_paid else "Full balance", bal))
        return opts


class PrivateStorage(FileSystemStorage):
    """Files under PRIVATE_MEDIA_ROOT, read from settings each time (so tests can point it elsewhere). No URLs."""

    @property
    def base_location(self):
        return settings.PRIVATE_MEDIA_ROOT

    @property
    def location(self):
        return os.path.abspath(self.base_location)

    @property
    def base_url(self):
        return None


def private_storage():
    """Payment screenshots live outside static/ and media/, so the web server never serves them:
    only the staff and review views read them, after checking who is asking."""
    return PrivateStorage()


def proof_path(instance, filename):
    from django.utils import timezone

    return f"payment-proofs/{timezone.now():%Y/%m}/{instance.booking.ref}-{secrets.token_hex(12)}.jpg"


class Payment(models.Model):
    """One payment the guest says they made: the amount, the screenshot and the team's decision."""
    SUBMITTED, APPROVED, REJECTED = "submitted", "approved", "rejected"
    STATUSES = [(SUBMITTED, "Awaiting verification"), (APPROVED, "Approved"), (REJECTED, "Rejected")]
    DEPOSIT, FULL, BALANCE, CUSTOM, REQUEST = "deposit", "full", "balance", "custom", "request"
    PLANS = [(DEPOSIT, "Deposit"), (FULL, "Full amount"), (BALANCE, "Balance"), (CUSTOM, "Custom amount"),
             (REQUEST, "Payment link amount")]
    UPI, BANK = "upi", "bank"
    METHODS = [(UPI, "UPI"), (BANK, "Bank transfer")]
    REASONS = [
        ("not_received", "We could not find this payment in our account"),
        ("failed", "The transaction was not successful"),
        ("amount", "The amount paid does not match the amount due"),
        ("unclear", "The screenshot does not show the payment details clearly"),
        ("other", "Other"),
    ]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="payments")
    amount = models.PositiveIntegerField("Amount (₹)")
    plan = models.CharField(max_length=10, choices=PLANS, default=DEPOSIT)
    method = models.CharField(max_length=10, choices=METHODS, default=UPI)
    reference = models.CharField("Transaction ID / UTR", max_length=64, blank=True)
    proof = models.FileField("Payment screenshot", storage=private_storage, upload_to=proof_path, max_length=200)
    status = models.CharField(max_length=12, choices=STATUSES, default=SUBMITTED, db_index=True)
    submitted_at = models.DateTimeField(auto_now_add=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.CharField(max_length=254, blank=True)
    reason = models.CharField("Rejection reason", max_length=20, choices=REASONS, blank=True)
    note = models.CharField("Note to the guest", max_length=400, blank=True)
    link = models.ForeignKey("PaymentLink", on_delete=models.SET_NULL, null=True, blank=True, related_name="payments",
                             help_text="The emailed payment link this was paid from, if any")

    class Meta:
        ordering = ["-submitted_at"]

    def __str__(self):
        return f"{self.booking.ref} · ₹{self.amount:,} · {self.get_status_display()}"

    @property
    def reason_text(self):
        return dict(self.REASONS).get(self.reason, "") if self.reason != "other" else ""


class PaymentLink(models.Model):
    """A payment link the team emails from the admin (Send payment link, 3 Dec 2026): the amount to pay now.
    The link opens the guest's private payment page with this amount chosen; they can still pick the full balance
    or another amount. It stays open until a payment made with it is under review or verified, or it expires."""
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="pay_links")
    amount = models.PositiveIntegerField("Amount (₹)")
    note = models.CharField("Note to the guest", max_length=400, blank=True)
    sent_to = models.EmailField()
    sent_by = models.CharField(max_length=254, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "payment link"

    def __str__(self):
        return f"{self.booking.ref} · ₹{self.amount:,} · {self.created_at:%d %b %Y}"

    @property
    def expired(self):
        from django.utils import timezone

        return timezone.now() >= self.expires_at

    @property
    def used(self):
        return self.payments.filter(status__in=[Payment.SUBMITTED, Payment.APPROVED]).exists()

    @property
    def is_open(self):
        return not self.expired and not self.used and self.booking.can_pay

    @property
    def state(self):
        if self.payments.filter(status=Payment.APPROVED).exists():
            return "Paid"
        if self.payments.filter(status=Payment.SUBMITTED).exists():
            return "Awaiting verification"
        if self.expired:
            return "Expired"
        return "Open" if self.booking.can_pay else "Closed"


PASS_IMAGE_W, PASS_IMAGE_H = 1080, 1350  # what the admin suggests; any size is accepted


class PassImageStorage(PrivateStorage):
    """Pass images uploaded in the admin. They sit in their own folder next to the payment screenshots, because that
    folder already exists on the server and the website may write to it; only /pass/image/<file> serves them."""

    @property
    def base_location(self):
        return os.path.join(settings.PRIVATE_MEDIA_ROOT, "pass-images")

    @property
    def base_url(self):
        return "/pass/image/"


def pass_image_storage():
    return PassImageStorage()


def pass_image_path(instance, filename):
    """A new name for every upload, so browsers can keep an image for good and still show a replaced one."""
    return f"{secrets.token_hex(12)}.jpg"


class EventPass(models.Model):
    """A pass sold on /pass (client, 28 Dec 2026). Every active one is shown, in this order: image, price, quantity."""
    name = models.CharField(max_length=80)
    image = models.ImageField(
        "Pass image", storage=pass_image_storage, upload_to=pass_image_path, max_length=120,
        help_text=f"Recommended size: {PASS_IMAGE_W} × {PASS_IMAGE_H} px (portrait). Any other size works too and is shown whole. "
                  "JPG, PNG or WebP, up to 8 MB. Use the same shape for both passes so their cards line up.")
    price = models.PositiveIntegerField("Pass price (₹)", validators=[MinValueValidator(1)], help_text="Per pass, in rupees. The guest pays the full amount.")
    terms = models.TextField("Terms of this pass", help_text="Opens in a popup. The guest must agree to it before paying. Leave an empty line between paragraphs.")
    is_active = models.BooleanField("Show on /pass", default=True)
    order = models.PositiveSmallIntegerField(default=0, help_text="Lowest first")

    class Meta:
        ordering = ["order", "pk"]
        verbose_name = "event pass"
        verbose_name_plural = "event passes (/pass page)"

    def __str__(self):
        return self.name


class BookingPass(models.Model):
    """One pass type in a /pass order. The price and the terms are kept as they were when the guest agreed to them."""
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="passes")
    event_pass = models.ForeignKey(EventPass, on_delete=models.PROTECT, related_name="lines")
    qty = models.PositiveSmallIntegerField("Quantity", default=1)
    unit_price = models.PositiveIntegerField("Price per pass (₹)")
    terms = models.TextField("Terms the guest agreed to", blank=True)

    class Meta:
        ordering = ["pk"]
        verbose_name = "event pass"
        verbose_name_plural = "event passes"

    def __str__(self):
        return f"{self.event_pass} × {self.qty}"

    @property
    def line_total(self):
        return self.unit_price * self.qty


class SalesTeamEmail(models.Model):
    """Who gets the 'payment screenshot to verify' emails. Add one row per person in the admin."""
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=120, blank=True)
    is_active = models.BooleanField("Receives payment emails", default=True)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["email"]
        verbose_name = "sales team email"
        verbose_name_plural = "sales team emails"

    def __str__(self):
        return f"{self.name} <{self.email}>" if self.name else self.email

    @classmethod
    def recipients(cls):
        """Active sales emails; the team inbox (TEAM_EMAIL) when none are added yet."""
        emails = list(cls.objects.filter(is_active=True).values_list("email", flat=True))
        return emails or [settings.TEAM_EMAIL]


class CRMBooking(Booking):
    """The CRM: every booking with its guests, filterable by payment status, exportable to Excel and importable
    from Excel (offline bookings too). Same table as Booking, its own admin page."""

    class Meta:
        proxy = True
        verbose_name = "CRM record"
        verbose_name_plural = "CRM"


class BookingActivity(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="lines")
    activity = models.ForeignKey(Activity, on_delete=models.PROTECT)
    people = models.PositiveSmallIntegerField(default=1)
    nights = models.PositiveSmallIntegerField(default=1, help_text="For per-night add-ons such as extra hotel nights")
    unit_price = models.PositiveIntegerField()

    class Meta:
        verbose_name = "activity add-on"

    @property
    def line_total(self):
        return self.unit_price * self.people * self.nights

    @property
    def qty_label(self):
        """e.g. "× 2" or "× 2 guests × 3 nights"."""
        if self.activity.per_night:
            return f"× {self.people} guest{'s' if self.people != 1 else ''} × {self.nights} night{'s' if self.nights != 1 else ''}"
        return f"× {self.people}"

    def __str__(self):
        return f"{self.activity} {self.qty_label}"


class BookingGuest(models.Model):
    """One person on the booking: one per Festival Pass (client, 28 Nov 2026)."""
    GENDERS = [("female", "Female"), ("male", "Male"), ("other", "Other")]
    SPORTS = [("skier", "Skier"), ("snowboarder", "Snowboarder")]
    LEVELS = [("beginner", "Beginner"), ("intermediate", "Intermediate"), ("expert", "Expert")]
    DIETS = [("veg", "Vegetarian"), ("nonveg", "Non-vegetarian")]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="people")
    order = models.PositiveSmallIntegerField(default=1)
    event_pass = models.ForeignKey(EventPass, on_delete=models.PROTECT, null=True, blank=True, related_name="+",
                                   help_text="Which pass this guest holds (/pass orders only)")
    name = models.CharField(max_length=120)
    phone = models.CharField("Mobile number", max_length=20, blank=True)
    email = models.EmailField(blank=True)
    # blank allowed for offline bookings imported from Excel; the website form makes them all required
    gender = models.CharField(max_length=10, choices=GENDERS, blank=True)
    sport = models.CharField(max_length=12, choices=SPORTS, blank=True)
    level = models.CharField("Skill level", max_length=12, choices=LEVELS, blank=True)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    weight_kg = models.PositiveSmallIntegerField("Weight (kg)", null=True, blank=True)
    height_cm = models.PositiveSmallIntegerField("Height (cm)", null=True, blank=True)
    dietary = models.CharField("Dietary requirements", max_length=10, choices=DIETS, blank=True)
    allergies = models.CharField("Food allergies and intolerances", max_length=300, blank=True)

    class Meta:
        ordering = ["order"]
        verbose_name = "guest"

    def __str__(self):
        return self.name

    @property
    def summary(self):
        """e.g. "Snowboarder · Beginner · 28 yrs · 62 kg · 168 cm · Vegetarian"."""
        bits = [self.get_sport_display(), self.get_level_display(), self.age and f"{self.age} yrs",
                self.weight_kg and f"{self.weight_kg} kg", self.height_cm and f"{self.height_cm} cm", self.get_dietary_display()]
        return " · ".join(str(b) for b in bits if b)
