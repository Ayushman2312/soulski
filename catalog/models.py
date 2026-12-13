"""Everything the website and the chatbot say about the festival lives here.

Edit it in /admin/ or reload it from data/soulski.json with:
    python manage.py load_soulski
"""
from django.db import models
from django.urls import reverse
from django.utils import timezone


def lines(text):
    return [ln.strip() for ln in (text or "").splitlines() if ln.strip()]


class Festival(models.Model):
    """Single row of festival-wide facts (dates, contact, company details)."""

    name = models.CharField(max_length=80, default="SOULSKI")
    tagline = models.CharField(max_length=160, default="Himalayan Ski Festival")
    edition = models.CharField(max_length=40, default="Season 01")
    organiser = models.CharField(max_length=120, default="Social Ski Club")
    location = models.CharField(max_length=120, default="Gulmarg, Kashmir")
    start_date = models.DateField()
    end_date = models.DateField()
    batch_size = models.PositiveSmallIntegerField(default=25, help_text="Guests per batch (week). Places left are counted from bookings")
    early_bird_ends = models.DateField(null=True, blank=True, help_text="Last day of the pre-sale / early-bird offer: it applies to bookings made on or before this date (IST)")
    early_bird_percent = models.PositiveSmallIntegerField(default=30, help_text="Early-bird discount, in percent")
    village_altitude_m = models.PositiveIntegerField(default=2650)
    top_altitude_m = models.PositiveIntegerField(default=3980)
    airport = models.CharField(max_length=80, default="Srinagar (SXR)")
    transfer_time = models.CharField(max_length=40, default="about 2 hours")
    whatsapp = models.CharField(max_length=30, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)
    address = models.TextField(blank=True)
    company_name = models.CharField(max_length=160, blank=True)
    gst_number = models.CharField(max_length=30, blank=True)
    instagram = models.URLField(blank=True)
    youtube = models.URLField(blank=True)
    balance_due_days = models.PositiveSmallIntegerField(default=20, help_text="The balance is due this many days before the trip begins")
    is_sample = models.BooleanField(default=True, help_text="Show the 'sample content' notice until real details are in.")

    class Meta:
        verbose_name = "Festival details"
        verbose_name_plural = "Festival details"

    def __str__(self):
        return f"{self.name} {self.edition}"

    @property
    def nights(self):
        return (self.end_date - self.start_date).days

    @property
    def days(self):
        return self.nights + 1

    def early_bird_active(self):
        return bool(self.early_bird_ends) and timezone.localdate() <= self.early_bird_ends  # inclusive: "Book by 20th December" (client, 1 Dec 2026)

    def batches(self):
        """One entry per week: dates, size and places left (non-cancelled bookings on a pass that needs a week)."""
        from django.db.models import Sum

        from bookings.models import Booking  # bookings depends on catalog, so import here

        weeks = {}
        for wk, d in ItineraryDay.objects.exclude(date=None).values_list("week", "date"):
            weeks.setdefault(wk, []).append(d)
        taken = dict(Booking.objects.exclude(status=Booking.CANCELLED).filter(week__isnull=False, package__needs_batch=True)
                     .order_by().values_list("week").annotate(n=Sum("guests")))
        return [{"n": wk, "start": min(ds), "end": max(ds), "size": self.batch_size, "taken": taken.get(wk, 0),
                 "left": max(0, self.batch_size - taken.get(wk, 0))} for wk, ds in sorted(weeks.items())]

    @property
    def places_total(self):
        b = self.batches()
        return sum(x["size"] for x in b) if b else self.batch_size

    @property
    def places_left(self):
        b = self.batches()
        return sum(x["left"] for x in b) if b else self.batch_size

    @classmethod
    def current(cls):
        return cls.objects.order_by("-start_date").first()


class PackageQuerySet(models.QuerySet):
    def active(self):
        """Passes on sale. Retired passes (the Festival Pass, replaced on 13 Dec 2026) stay in the table for the
        bookings that point to them, but are never shown or sold."""
        return self.filter(is_active=True)


class Package(models.Model):
    # the pass's colour on its card comes from its slug: .tier-platinum, .tier-gold, .tier-silver (client, 13 Dec 2026)
    TIERS = ("platinum", "gold", "silver")

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    badge = models.CharField(max_length=40, blank=True, help_text="Small label on the pass card, e.g. Most Popular")
    is_active = models.BooleanField(default=True, help_text="On sale. Untick to retire a pass that bookings still point to")
    tagline = models.CharField(max_length=160)
    description = models.TextField()
    best_for = models.CharField(max_length=160)
    price_per_person = models.PositiveIntegerField(help_text="INR")
    deposit_per_person = models.PositiveIntegerField(help_text="INR, paid to reserve")
    stay_deposit_per_person = models.PositiveIntegerField(
        null=True, blank=True, help_text="INR per person, paid to reserve when accommodation is added (passes that allow a stay). "
        "Empty: the normal deposit applies.")
    includes = models.TextField(help_text="One item per line")
    excludes = models.TextField(blank=True, help_text="One item per line")
    note = models.TextField(blank=True, help_text="Optional 'Please note' shown on the package card")
    early_bird = models.BooleanField(default=False, help_text="Gets the festival's early-bird discount until the early-bird date")
    presale_price = models.PositiveIntegerField(
        null=True, blank=True, help_text="INR. Fixed pre-sale price charged until the early-bird date, shown against the struck-out "
        "price per person. Leave empty to use the festival's early-bird percentage instead.")
    accommodation_price = models.PositiveIntegerField(
        null=True, blank=True, help_text="INR. The stay's share of the price per person. When set, the pass shows its price as "
        "'Festival pass ₹X + Accommodation cost ₹Y = Total'.")
    stay_discount_per_person = models.PositiveIntegerField(
        null=True, blank=True, help_text="INR off each pass when the guest also books accommodation, for bookings made before "
        "the festival's pre-sale (early-bird) date. Empty: no discount.")
    needs_batch = models.BooleanField(default=True, help_text="Guests choose a week (batch) and count towards its places")
    stay_optional = models.BooleanField(default=False, help_text="Guests on this pass can add accommodation (a room type, twin sharing or solo) when they book")
    is_popular = models.BooleanField(default=False)
    image = models.CharField(max_length=200, default="img/photos/s-powder.jpg", help_text="Path inside /static/")
    aliases = models.CharField(max_length=200, blank=True, help_text="Comma-separated words the chatbot should match")
    order = models.PositiveSmallIntegerField(default=0)

    objects = PackageQuerySet.as_manager()

    class Meta:
        ordering = ["order", "price_per_person"]

    def __str__(self):
        return self.name

    @property
    def tier(self):
        """platinum / gold / silver: the colour of the pass card, or "" for any other pass."""
        return self.slug if self.slug in self.TIERS else ""

    @property
    def on_offer(self):
        fest = Festival.current()
        return bool(self.early_bird and fest and fest.early_bird_active())

    @property
    def festival_price(self):
        """The festival part of the price, without any stay share (accommodation_price)."""
        return self.price_per_person - (self.accommodation_price or 0)

    @property
    def offer_kind(self):
        """What the reduced price is called on the site: "Pre-sale" for a fixed price, else "Early-bird"."""
        return "Pre-sale" if self.presale_price else "Early-bird"

    @property
    def offer_label(self):
        if self.presale_price:
            return "Pre-sale price"
        fest = Festival.current()
        return f"{fest.early_bird_percent if fest else 0}% early-bird price"

    @property
    def price_now(self):
        """Price per person today: the pre-sale price (or early-bird discount) while the offer runs."""
        if self.on_offer:
            if self.presale_price:
                return self.presale_price
            return int(round(self.price_per_person * (100 - Festival.current().early_bird_percent) / 100))
        return self.price_per_person

    @property
    def stay_discount_now(self):
        """INR off each pass for booking it with accommodation, today: the pre-sale discount (client, 1 Dec 2026),
        only before the festival's early-bird date. 0 once that date has passed or when none is set."""
        fest = Festival.current()
        if self.stay_optional and self.stay_discount_per_person and fest and fest.early_bird_active():
            return self.stay_discount_per_person
        return 0

    def deposit_for(self, with_stay):
        """Deposit per person: the higher one when the guest adds accommodation."""
        return self.stay_deposit_per_person if (with_stay and self.stay_optional and self.stay_deposit_per_person) else self.deposit_per_person

    @property
    def has_stay_deposit(self):
        return bool(self.stay_optional and self.stay_deposit_per_person)

    def includes_list(self):
        return lines(self.includes)

    def excludes_list(self):
        return lines(self.excludes)

    def all_includes(self, _seen=None):
        """Includes with any 'Everything in <Package>' line expanded into that package's items."""
        seen = _seen or {self.pk}
        out = []
        for ln in self.includes_list():
            if ln.lower().startswith("everything in "):
                other = Package.objects.filter(name__iexact=ln[14:].strip()).first()
                if other and other.pk not in seen:
                    seen.add(other.pk)
                    out += [x for x in other.all_includes(seen) if x not in out]
                    continue
            if ln not in out:
                out.append(ln)
        return out


class RoomType(models.Model):
    """A room guests can add to a pass that allows it (Package.stay_optional), for the festival's nights.

    Priced per room, per night. Twin sharing: each guest pays half the room rate. Solo: the guest pays the whole rate.
    E.g. Premium Room ₹14,000 a night: twin sharing ₹7,000 x 6 nights = ₹42,000 per person, solo ₹84,000."""

    SHARED, SOLO = "shared", "solo"
    OCCUPANCY = [(SHARED, "Twin sharing (2 guests per room)"), (SOLO, "Single room")]

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    note = models.CharField(max_length=160, blank=True, help_text="Short line shown with the room, e.g. Bigger in size and Bathtub")
    price_per_night = models.PositiveIntegerField(help_text="INR, for the whole room, per night")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order", "price_per_night"]

    def __str__(self):
        return self.name

    def night_rate(self, occupancy):
        """What one guest pays per night."""
        return self.price_per_night // 2 if occupancy == self.SHARED else self.price_per_night

    def per_guest(self, occupancy, nights):
        return self.night_rate(occupancy) * nights


class Pillar(models.Model):
    """The six arms of the SOULSKI snowflake: the six things a package can cover.
    `packages` lists the package slugs that include this pillar."""

    title = models.CharField(max_length=60)
    body = models.CharField(max_length=200)
    packages = models.CharField(max_length=200, help_text="Comma-separated package slugs that include this")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.title

    def package_list(self):
        return [p.strip() for p in self.packages.split(",") if p.strip()]


class PackingGroup(models.Model):
    """One group of the "Things to carry" list, e.g. Footwear."""

    title = models.CharField(max_length=60)
    items = models.TextField(help_text="One item per line")
    icon = models.CharField(max_length=30, default="list", help_text="Icon name from the site's icon set")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]
        verbose_name = "things-to-carry group"
        verbose_name_plural = "things to carry"

    def __str__(self):
        return self.title

    def item_list(self):
        return lines(self.items)


class Activity(models.Model):
    ADVENTURE, WELLNESS, CULTURE, MUSIC, STAY = "adventure", "wellness", "culture", "music", "stay"
    CATEGORIES = [(ADVENTURE, "Adventure"), (WELLNESS, "Wellness"), (CULTURE, "Culture"), (MUSIC, "Music"), (STAY, "Extra nights")]
    CATEGORY_BLURB = {
        ADVENTURE: "Snow, speed and big views.",
        WELLNESS: "Slow down between the big days.",
        CULTURE: "Kashmir at the table.",
        MUSIC: "Where the day ends loud.",
        STAY: "Arrive early or extend your festival.",
    }

    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    category = models.CharField(max_length=20, choices=CATEGORIES)
    summary = models.CharField(max_length=200)
    description = models.TextField()
    highlights = models.TextField(blank=True, help_text="One per line")
    price_per_person = models.PositiveIntegerField(help_text="INR")
    price_unit = models.CharField(max_length=40, default="per person")
    duration = models.CharField(max_length=60)
    level = models.CharField(max_length=60, default="All levels")
    min_age = models.PositiveSmallIntegerField(default=12)
    when = models.CharField(max_length=120, blank=True, help_text="e.g. Daily, 14:00–16:00")
    image = models.CharField(max_length=200, default="img/photos/s-powder.jpg")
    aliases = models.CharField(max_length=200, blank=True, help_text="Comma-separated words the chatbot should match")
    is_addon = models.BooleanField(default=True, help_text="Sold as a paid add-on. Untick for experiences that only come with a package")
    per_night = models.BooleanField(default=False, help_text="Priced per person, per night: the booking counts nights and charges every guest")
    room = models.ForeignKey("RoomType", on_delete=models.PROTECT, null=True, blank=True, related_name="extra_nights",
                             help_text="Extra hotel nights in this room type: priced from its rate (twin sharing pays half per guest, "
                                       "solo the whole rate) and only bookable with accommodation")
    included_in = models.CharField(max_length=200, blank=True,
                                   help_text="Comma-separated package slugs that already include this (not charged again)")
    order = models.PositiveSmallIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["category", "order", "name"]
        verbose_name_plural = "activities"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        # no activity pages any more (client, 27 Nov 2026): an add-on opens the booking builder with it added,
        # anything else points to the festival highlight (The Week) page
        if self.is_addon:
            return reverse("bookings:builder") + f"?add={self.slug}"
        return reverse("catalog:week")

    def highlights_list(self):
        return lines(self.highlights)

    @property
    def shared_night(self):
        """Per guest, per night when sharing (extra-night add-ons tied to a room)."""
        return self.room.night_rate(RoomType.SHARED) if self.room_id else None

    def included_slugs(self):
        return [s.strip() for s in self.included_in.split(",") if s.strip()]

    def included_packages(self):
        return list(Package.objects.filter(slug__in=self.included_slugs()))


class Stay(models.Model):
    slug = models.SlugField(unique=True)
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=60, help_text="e.g. Chalet, Hotel, Houseboat")
    location = models.CharField(max_length=80)
    summary = models.CharField(max_length=200)
    description = models.TextField()
    room_types = models.TextField(help_text="One per line")
    amenities = models.TextField(help_text="One per line")
    distance = models.CharField(max_length=80, help_text="e.g. 5 min walk to the gondola")
    nights = models.CharField(max_length=60, default="Nights 2–7")
    gallery = models.TextField(blank=True, help_text="4 to 6 photo paths inside /static/, one per line, e.g. img/stay/grand-mumtaz-1.jpg")
    image = models.CharField(max_length=200, default="img/photos/s-chalet.jpg")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name

    def room_list(self):
        return lines(self.room_types)

    def amenity_list(self):
        return lines(self.amenities)

    def gallery_list(self):
        return lines(self.gallery)


class ItineraryDay(models.Model):
    WEEKS = [(1, "Week 1"), (2, "Week 2")]

    week = models.PositiveSmallIntegerField(choices=WEEKS, default=1)
    number = models.PositiveSmallIntegerField(help_text="Day number within the week, 1–7")
    date = models.DateField(null=True, blank=True)
    title = models.CharField(max_length=80)
    summary = models.TextField(blank=True, help_text="Not shown on the site: day cards show only the schedule lines (client content)")
    schedule = models.TextField(help_text="One line per item. Optionally add a time first:  07:30 | Breakfast at the chalet")
    tags = models.CharField(max_length=160, blank=True, help_text="Comma-separated")
    image = models.CharField(max_length=200, default="img/photos/s-powder.jpg")

    class Meta:
        ordering = ["week", "number"]
        constraints = [models.UniqueConstraint(fields=["week", "number"], name="unique_week_day")]

    def __str__(self):
        return f"Week {self.week} · Day {self.number:02d} · {self.title}"

    def schedule_list(self):
        out = []
        for ln in lines(self.schedule):
            time, _, item = ln.partition("|")
            out.append({"time": time.strip(), "item": item.strip()} if item else {"time": "", "item": time.strip()})
        return out

    def tag_list(self):
        return [t.strip() for t in self.tags.split(",") if t.strip()]


class FAQQuerySet(models.QuerySet):
    def for_pages(self):
        """FAQs for the FAQ page and the topic pages (stay, packages, activities, safety)."""
        return self.filter(placement__in=["pages", "both"])

    def for_home(self):
        return self.filter(placement__in=["home", "both"]).order_by("home_order", "pk")


class FAQ(models.Model):
    PLACEMENTS = [("pages", "FAQ page and topic pages"), ("home", "Home page only"), ("both", "Home page, FAQ page and topic pages")]
    CATEGORIES = [
        ("skiing", "Skiing"), ("activities", "Activities"), ("travel", "Travel"), ("stay", "Accommodation"),
        ("money", "Money"), ("safety", "Safety"), ("booking", "Booking"),
    ]
    category = models.CharField(max_length=20, choices=CATEGORIES)
    question = models.CharField(max_length=200)
    answer = models.TextField()
    keywords = models.CharField(max_length=250, blank=True, help_text="Comma-separated words people might type")
    order = models.PositiveSmallIntegerField(default=0)
    placement = models.CharField(max_length=10, choices=PLACEMENTS, default="pages", help_text="Where this question is shown")
    home_order = models.PositiveSmallIntegerField(default=0, help_text="Position in the home page's “Good to know” list")

    objects = FAQQuerySet.as_manager()

    class Meta:
        ordering = ["category", "order"]
        verbose_name = "FAQ"
        verbose_name_plural = "FAQs"

    def __str__(self):
        return self.question


class TeamMember(models.Model):
    name = models.CharField(max_length=80)
    role = models.CharField(max_length=80)
    bio = models.TextField()
    photo = models.CharField(max_length=200, blank=True)
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Partner(models.Model):
    name = models.CharField(max_length=80)
    kind = models.CharField(max_length=80, help_text="e.g. Hotel partner")
    url = models.URLField(blank=True)
    confirmed = models.BooleanField(default=False, help_text="Only confirmed partners are shown by name")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["order"]

    def __str__(self):
        return self.name


class Promise(models.Model):
    """Trust points: safety, guarantees and logistics."""

    SAFETY, PROMISE = "safety", "promise"
    title = models.CharField(max_length=80)
    body = models.TextField()
    kind = models.CharField(max_length=20, choices=[(SAFETY, "Safety & logistics"), (PROMISE, "Our promise")])
    icon = models.CharField(max_length=30, default="shield", help_text="Icon name: shield, guide, medical, car, cloud, refund, lock, group, chat, mountain")
    order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["kind", "order"]

    def __str__(self):
        return self.title


class LegalPage(models.Model):
    slug = models.SlugField(unique=True)
    title = models.CharField(max_length=80)
    intro = models.TextField(blank=True, help_text="Optional short paragraph shown above the sections")
    body = models.TextField(help_text="Plain text. Blank lines start new paragraphs; lines starting with '## ' become headings; "
                                      "lines starting with '• ' or '- ' become bullet points.")
    accordion = models.BooleanField(default=False, help_text="Show each '## ' heading as a numbered section that opens and closes")
    updated = models.DateField(auto_now=True)

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("core:legal", args=[self.slug])

    def blocks(self):
        out = []
        for para in (self.body or "").split("\n\n"):
            para = para.strip()
            if not para:
                continue
            if para.startswith("## "):
                out.append({"h": para[3:]})
            else:
                out += self._para(para)
        return out

    @staticmethod
    def _para(para):
        """A paragraph becomes text blocks and bullet lists ({"p": ...} / {"ul": [...]})."""
        out, text, items = [], [], []
        for ln in para.splitlines():
            ln = ln.strip()
            if ln[:2] in ("• ", "- "):
                if text:
                    out.append({"p": "\n".join(text)})
                    text = []
                items.append(ln[2:].strip())
            elif ln:
                if items:
                    out.append({"ul": items})
                    items = []
                text.append(ln)
        if text:
            out.append({"p": "\n".join(text)})
        if items:
            out.append({"ul": items})
        return out

    def sections(self):
        """[{"title": ..., "blocks": [...]}, ...]: one per '## ' heading, for the accordion layout."""
        out = []
        for b in self.blocks():
            if "h" in b:
                out.append({"title": b["h"], "blocks": []})
            elif out:
                out[-1]["blocks"].append(b)
            else:
                out.append({"title": "", "blocks": [b]})
        return out
