"""A booking is a request: package + guests + optional accommodation (room, sharing or solo) + paid activity add-ons.
The team confirms it (status) and handles payment offline until a gateway is added."""
import secrets

from django.conf import settings
from django.db import models

from catalog.models import Activity, ItineraryDay, Package, RoomType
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
    room = models.ForeignKey(RoomType, on_delete=models.PROTECT, null=True, blank=True, help_text="Accommodation added to the pass, if any")
    occupancy = models.CharField(max_length=10, choices=RoomType.OCCUPANCY, blank=True)
    room_nights = models.PositiveSmallIntegerField(default=0)
    room_unit_price = models.PositiveIntegerField(default=0, help_text="INR per guest for the whole stay")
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
    def room_total(self):
        return self.room_unit_price * self.guests if self.room_id else 0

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
    def total(self):
        return self.package_total + self.room_total + self.activities_total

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


class BookingGuest(models.Model):
    """One person on the booking: one per Festival Pass (client, 28 Nov 2026)."""
    GENDERS = [("female", "Female"), ("male", "Male"), ("other", "Other")]
    SPORTS = [("skier", "Skier"), ("snowboarder", "Snowboarder")]
    LEVELS = [("beginner", "Beginner"), ("intermediate", "Intermediate"), ("expert", "Expert")]
    DIETS = [("veg", "Vegetarian"), ("nonveg", "Non-vegetarian")]

    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name="people")
    order = models.PositiveSmallIntegerField(default=1)
    name = models.CharField(max_length=120)
    phone = models.CharField("Mobile number", max_length=20)
    email = models.EmailField()
    gender = models.CharField(max_length=10, choices=GENDERS)
    sport = models.CharField(max_length=12, choices=SPORTS)
    level = models.CharField("Skill level", max_length=12, choices=LEVELS)
    age = models.PositiveSmallIntegerField()
    weight_kg = models.PositiveSmallIntegerField("Weight (kg)")
    height_cm = models.PositiveSmallIntegerField("Height (cm)")
    dietary = models.CharField("Dietary requirements", max_length=10, choices=DIETS)
    allergies = models.CharField("Food allergies and intolerances", max_length=300, blank=True)

    class Meta:
        ordering = ["order"]
        verbose_name = "guest"

    def __str__(self):
        return self.name

    @property
    def summary(self):
        """e.g. "Snowboarder · Beginner · 28 yrs · 62 kg · 168 cm · Vegetarian"."""
        return (f"{self.get_sport_display()} · {self.get_level_display()} · {self.age} yrs · {self.weight_kg} kg · "
                f"{self.height_cm} cm · {self.get_dietary_display()}")
