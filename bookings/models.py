"""A booking is a request: package + guests + paid activity add-ons.
The team confirms it (status) and handles payment offline until a gateway is added."""
import secrets

from django.conf import settings
from django.db import models

from catalog.models import Activity, ItineraryDay, Package
from core.dates import span


def new_ref():
    return "SSK-" + "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(6))


class Booking(models.Model):
    REQUESTED, CONFIRMED, DEPOSIT_PAID, PAID, CANCELLED = "requested", "confirmed", "deposit_paid", "paid", "cancelled"
    STATUSES = [(REQUESTED, "Requested"), (CONFIRMED, "Confirmed · awaiting deposit"), (DEPOSIT_PAID, "Deposit paid"), (PAID, "Paid in full"), (CANCELLED, "Cancelled")]
    STEP = {REQUESTED: 1, CONFIRMED: 2, DEPOSIT_PAID: 3, PAID: 4, CANCELLED: 0}

    ref = models.CharField(max_length=12, unique=True, default=new_ref, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    package = models.ForeignKey(Package, on_delete=models.PROTECT, null=True, blank=True)
    guests = models.PositiveSmallIntegerField(default=1)
    week = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Batch (festival week) the guests are coming for")
    package_unit_price = models.PositiveIntegerField(default=0)
    deposit_unit = models.PositiveIntegerField(default=0)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUSES, default=REQUESTED)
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
    def activities_total(self):
        return sum(line.line_total for line in self.lines.all())

    @property
    def total(self):
        return self.package_total + self.activities_total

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
