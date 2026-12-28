"""CRM Excel export and import (29 Nov 2026).

Export: one row per guest (every detail the Book Now form asks for), with the booking's details repeated on each row,
so the sheet sorts and filters cleanly. A booking without guest details still gets one row.

Import: the same layout. Rows are matched to bookings by "Booking ref" and to guests by "Guest no.":
  * a known ref updates that booking and its guests (empty cells leave the current value alone)
  * an empty ref matches the booking with the same account email and lead guest name (so importing a file twice
    doesn't duplicate it); otherwise, and for an unknown ref, a new booking is created (Source: offline) for
    "Account email", or guest 1's email.
    That person can then sign in on the website with that email and a one-time code, and sees the booking.
  * columns marked (read only), such as totals, are worked out by the site and ignored on import.
No emails are sent by an import.

Event pass orders from the /pass page (28 Dec 2026) are exported too. Importing one back updates its guests, statuses,
amount paid and notes; what was bought stays as the guest ordered it, and new ones can't be added from Excel.
"""
import io
import re
from datetime import datetime

from django.db import transaction
from django.utils import timezone

from catalog.models import Festival, Package, RoomType

from .models import Booking, BookingGuest, new_ref

SHEET = "Bookings"
# (header, importable)
BOOKING_COLS = [
    ("Booking ref", True), ("Payment status", True), ("Booking status", True), ("Source", True), ("Booked on", False),
    ("Account email", True), ("Pass", True), ("Week", True), ("Passes", True), ("Accommodation", True), ("Room sharing", True),
    ("Add-ons", False), ("Total (₹)", False), ("Deposit (₹)", False), ("Amount paid (₹)", True), ("Balance (₹)", False),
    ("Last transaction ID", False), ("Notes", True),
]
GUEST_COLS = [
    ("Guest no.", True), ("Guest name", True), ("Mobile", True), ("Guest email", True), ("Gender", True), ("Sport", True),
    ("Skill level", True), ("Age", True), ("Weight (kg)", True), ("Height (cm)", True), ("Dietary", True), ("Allergies", True),
    ("Guest pass", False),  # /pass orders: which event pass this guest holds
]
COLUMNS = BOOKING_COLS + GUEST_COLS
GUEST_FIELDS = {"Guest name": "name", "Mobile": "phone", "Guest email": "email", "Gender": "gender", "Sport": "sport",
                "Skill level": "level", "Age": "age", "Weight (kg)": "weight_kg", "Height (cm)": "height_cm",
                "Dietary": "dietary", "Allergies": "allergies"}
CHOICES = {"gender": BookingGuest.GENDERS, "sport": BookingGuest.SPORTS, "level": BookingGuest.LEVELS, "dietary": BookingGuest.DIETS}
NUMBERS = {"age": (1, 120), "weight_kg": (5, 300), "height_cm": (40, 260)}
SHARING = {"twin": RoomType.SHARED, "twin sharing": RoomType.SHARED, "shared": RoomType.SHARED, "sharing": RoomType.SHARED,
           "single": RoomType.SOLO, "single room": RoomType.SOLO, "solo": RoomType.SOLO}
MAX_ROWS = 5000


# ---------------------------------------------------------------- export
def _booking_cells(b):
    last = next((p for p in b.payments.all() if p.reference), None)
    return [
        b.ref, b.get_payment_status_display(), b.get_status_display(), b.get_source_display(),
        timezone.localtime(b.created_at).replace(tzinfo=None), b.user.email,
        b.items_label if b.is_pass_order else b.package.name if b.package else "",
        b.week or "", b.guests, b.room.name if b.room else "",
        ("Twin sharing" if b.occupancy == RoomType.SHARED else "Single room") if b.room else "",
        "; ".join(f"{l.activity.name} {l.qty_label}" for l in b.lines.all()),
        b.total, b.deposit_total, b.amount_paid, b.balance, last.reference if last else "", b.notes,
    ]


def _guest_cells(g):
    if not g:
        return [""] * len(GUEST_COLS)
    return [g.order, g.name, g.phone, g.email, g.get_gender_display(), g.get_sport_display(), g.get_level_display(),
            g.age or "", g.weight_kg or "", g.height_cm or "", g.get_dietary_display(), g.allergies,
            g.event_pass.name if g.event_pass else ""]


def export_workbook(queryset):
    """An .xlsx (bytes) of the bookings in queryset, one row per guest."""
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = SHEET
    head_font = Font(bold=True, color="F2F3EE", name="Calibri")
    fill = PatternFill("solid", fgColor="12261F")
    ro_fill = PatternFill("solid", fgColor="5F7369")
    ws.append([h + ("" if ok else " (read only)") for h, ok in COLUMNS])
    for i, (h, ok) in enumerate(COLUMNS, 1):
        c = ws.cell(row=1, column=i)
        c.font, c.fill = head_font, fill if ok else ro_fill
        c.alignment = Alignment(vertical="center", wrap_text=True)
        if not ok:
            c.comment = Comment("Worked out by the website. Ignored on import.", "SOULSKI")
    ws.row_dimensions[1].height = 34

    qs = queryset.select_related("user", "package", "room").prefetch_related("people__event_pass", "lines__activity", "passes__event_pass", "payments")
    band = PatternFill("solid", fgColor="F2F3EE")
    for n, b in enumerate(qs):
        people = list(b.people.all()) or [None]
        for g in people:
            ws.append(_booking_cells(b) + _guest_cells(g))
            if n % 2:
                for c in ws[ws.max_row]:
                    c.fill = band
    widths = {"Booking ref": 12, "Booked on": 17, "Account email": 28, "Pass": 22, "Add-ons": 34, "Notes": 30,
              "Guest name": 22, "Guest email": 28, "Allergies": 24, "Accommodation": 20, "Payment status": 20, "Booking status": 24}
    for i, (h, _) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(h, 14)
    for row in ws.iter_rows(min_row=2, min_col=5, max_col=5):
        for c in row:
            c.number_format = "dd mmm yyyy hh:mm"
    for h in ("Total (₹)", "Deposit (₹)", "Amount paid (₹)", "Balance (₹)"):
        col = [x for x, _ in COLUMNS].index(h) + 1
        for row in ws.iter_rows(min_row=2, min_col=col, max_col=col):
            for c in row:
                c.number_format = "#,##,##0"
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = ws.dimensions

    info = wb.create_sheet("Read me")
    lines = [
        "SOULSKI CRM export", f"Exported {timezone.localtime():%d %b %Y, %H:%M} IST · {qs.count()} bookings", "",
        "Importing this file back (Admin → CRM → Import Excel):",
        "• One row per guest. Rows with the same Booking ref belong to one booking; Guest no. says which guest.",
        "• A known Booking ref updates that booking. Empty cells keep the current value.",
        "• Leave Booking ref empty (or use a new one) to add an offline booking. Fill Account email, or the guest email of guest 1.",
        "  Without a ref, a booking with the same Account email and lead guest name is updated instead of added again.",
        "  That person can then sign in on the website with their email and a one-time code to see the booking.",
        "• Columns marked (read only) are worked out by the website and ignored.",
        "• Event pass orders (/pass page): the passes bought can't be changed here; guests, statuses, amount paid and notes can.",
        "• Pass and Accommodation: use the names shown on the website. Room sharing: Twin sharing or Single room.",
        "• Payment status: Pending, Awaiting verification, Approved or Rejected. No emails are sent by an import.",
    ]
    for line in lines:
        info.append([line])
    info["A1"].font = Font(bold=True, size=14, color="24453A")
    info.column_dimensions["A"].width = 120

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------------------------------------------------------------- import
def _norm(h):
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\(read only\)", "", str(h or "").lower()))


HEADER_KEYS = {_norm(h): h for h, _ in COLUMNS}
HEADER_KEYS.update({_norm("Ref"): "Booking ref", _norm("Email"): "Account email", _norm("Name"): "Guest name",
                    _norm("Phone"): "Mobile", _norm("Guests"): "Passes", _norm("Status"): "Booking status",
                    _norm("Amount paid"): "Amount paid (₹)", _norm("Weight"): "Weight (kg)", _norm("Height"): "Height (cm)",
                    _norm("Level"): "Skill level", _norm("Dietary requirements"): "Dietary", _norm("Room"): "Accommodation"})


def _text(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, datetime):
        return v.isoformat()
    return str(v).strip()


def _int(v, label):
    t = re.sub(r"[₹,\s]", "", _text(v))
    if not t:
        return None
    try:
        return int(float(t))
    except ValueError:
        raise ValueError(f"{label} should be a number, not “{_text(v)}”")


def _choice(v, choices, label):
    t = _text(v).lower()
    if not t:
        return None
    for code, display in choices:
        if t in (code.lower(), display.lower()):
            return code
    raise ValueError(f"{label} “{_text(v)}” isn't one of: {', '.join(d for _, d in choices)}")


def _find(model, v, label):
    t = _text(v)
    if not t:
        return None
    obj = model.objects.filter(name__iexact=t).first() or model.objects.filter(slug__iexact=t).first()
    if not obj:
        raise ValueError(f"{label} “{t}” isn't on the website (use one of: {', '.join(model.objects.values_list('name', flat=True))})")
    return obj


class ImportResult:
    def __init__(self):
        self.created = self.updated = self.guests_created = self.guests_updated = self.users_created = 0
        self.errors = []

    @property
    def summary(self):
        return (f"{self.created} new booking{'s' if self.created != 1 else ''}, {self.updated} updated, "
                f"{self.guests_created} guest{'s' if self.guests_created != 1 else ''} added, {self.guests_updated} updated, "
                f"{self.users_created} new account{'s' if self.users_created != 1 else ''}")


def read_rows(fileobj):
    """[(excel_row_number, {header: value})] from the Bookings sheet (or the first sheet)."""
    from openpyxl import load_workbook

    try:
        wb = load_workbook(fileobj, read_only=True, data_only=True)
    except Exception:
        raise ValueError("That file couldn't be read. Please upload an .xlsx file (Excel or Google Sheets → Download → .xlsx).")
    ws = wb[SHEET] if SHEET in wb.sheetnames else wb.worksheets[0]
    rows = ws.iter_rows(values_only=True)
    header = next(rows, None) or ()
    cols = {i: HEADER_KEYS[_norm(h)] for i, h in enumerate(header) if _norm(h) in HEADER_KEYS}
    if not any(h in cols.values() for h in ("Booking ref", "Account email", "Guest email", "Guest name")):
        raise ValueError("No CRM columns found in the first row. Start from an exported CRM file so the headings match.")
    out = []
    for n, row in enumerate(rows, 2):
        if n > MAX_ROWS + 1:
            raise ValueError(f"That file has more than {MAX_ROWS} rows. Please split it.")
        data = {cols[i]: v for i, v in enumerate(row) if i in cols}
        if any(_text(v) for v in data.values()):
            out.append((n, data))
    wb.close()
    return out


def import_workbook(fileobj):
    result = ImportResult()
    try:
        rows = read_rows(fileobj)
    except ValueError as e:
        result.errors.append(str(e))
        return result
    groups, order = {}, []
    for n, data in rows:
        ref = _text(data.get("Booking ref")).upper()
        key = ref or f"new:{(_text(data.get('Account email')) or _text(data.get('Guest email'))).lower() or n}"
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append((n, data))
    for key in order:
        group = groups[key]
        try:
            with transaction.atomic():
                _import_booking(group, result)
        except ValueError as e:
            rows_txt = ", ".join(str(n) for n, _ in group[:6]) + ("…" if len(group) > 6 else "")
            result.errors.append(f"Row {rows_txt}: {e}")
    return result


def _first(group, header):
    for _, d in group:
        if _text(d.get(header)):
            return d.get(header)
    return None


def _import_booking(group, result):
    from accounts.models import User

    ref = _text(_first(group, "Booking ref")).upper()
    booking = Booking.objects.filter(ref=ref).first() if ref else None
    if not ref:  # no ref: the same account email and lead guest as an earlier import is that booking, not a new one
        email = (_text(_first(group, "Account email")) or _text(_first(group, "Guest email"))).lower()
        lead = next((_text(d.get("Guest name")) for _, d in group if _text(d.get("Guest name"))), "")
        if email and lead:
            booking = (Booking.objects.filter(kind=Booking.FESTIVAL, user__email__iexact=email, people__order=1, people__name__iexact=lead)
                       .order_by("-created_at").first())
    created = booking is None
    if created:
        email = (_text(_first(group, "Account email")) or _text(_first(group, "Guest email"))).lower()
        if not email or "@" not in email:
            raise ValueError("a new booking needs an Account email (or the guest email of guest 1)")
        user = User.objects.filter(email__iexact=email).first()
        if not user:
            user = User.objects.create_user(email=email)  # signs in with a one-time code, like every guest
            result.users_created += 1
        if ref and not re.fullmatch(r"[A-Z0-9][A-Z0-9-]{2,11}", ref):
            raise ValueError(f"Booking ref “{ref}” should be up to 12 letters, digits or dashes")
        booking = Booking(user=user, ref=ref or new_ref(), source=Booking.OFFLINE, guests=1)
    if booking.is_pass_order:  # what was bought on /pass isn't edited from Excel
        group = [(n, {k: v for k, v in d.items() if k not in ("Pass", "Week", "Passes", "Accommodation", "Room sharing")}) for n, d in group]

    pkg = _find(Package, _first(group, "Pass"), "Pass")
    if pkg and (created or pkg.pk != booking.package_id):
        booking.package, booking.package_unit_price, booking.deposit_unit = pkg, pkg.price_now, pkg.deposit_per_person
    week = _int(_first(group, "Week"), "Week")
    if week is not None:
        booking.week = week or None
    passes = _int(_first(group, "Passes"), "Passes")
    guest_rows = [d for _, d in group if any(_text(d.get(h)) for h in GUEST_FIELDS)]
    if passes is not None:
        booking.guests = max(1, min(passes, 50))
    elif created:
        booking.guests = max(1, len(guest_rows))

    room_v = _text(_first(group, "Accommodation"))
    occ = SHARING.get(_text(_first(group, "Room sharing")).lower())
    if _text(_first(group, "Room sharing")) and not occ:
        raise ValueError("Room sharing should be Twin sharing or Single room")
    if room_v.lower() in ("none", "no", "-"):
        booking.room, booking.occupancy, booking.room_nights, booking.room_unit_price = None, "", 0, 0
        booking.stay_discount_unit = 0
    elif room_v:
        room = _find(RoomType, room_v, "Accommodation")
        occ = occ or booking.occupancy or RoomType.SHARED
        if created or room.pk != booking.room_id or occ != booking.occupancy:
            fest = Festival.current()
            booking.room, booking.occupancy, booking.room_nights = room, occ, fest.nights if fest else 6
            booking.room_unit_price = room.per_guest(occ, booking.room_nights)
            if booking.package:
                booking.deposit_unit = booking.package.deposit_for(True)
                if created or not booking.stay_discount_unit:  # the pre-sale discount, while it runs
                    booking.stay_discount_unit = booking.package.stay_discount_now
    elif occ and booking.room_id and occ != booking.occupancy:
        booking.occupancy, booking.room_unit_price = occ, booking.room.per_guest(occ, booking.room_nights)

    pay = _choice(_first(group, "Payment status"), Booking.PAYMENT_STATUSES, "Payment status")
    if pay:
        booking.payment_status = pay
    status = _choice(_first(group, "Booking status"), Booking.STATUSES, "Booking status")
    if status:
        booking.status = status
    source = _choice(_first(group, "Source"), Booking.SOURCES + [(Booking.OFFLINE, "Offline")], "Source")
    if source:
        booking.source = source
    paid = _int(_first(group, "Amount paid (₹)"), "Amount paid")
    if paid is not None:
        booking.amount_paid = max(0, paid)
    notes = _text(_first(group, "Notes"))
    if notes:
        booking.notes = notes[:2000]
    booking.save()
    result.created += created
    result.updated += not created

    existing = {g.order: g for g in booking.people.all()}
    next_no = max(existing, default=0)
    for d in guest_rows:
        no = _int(d.get("Guest no."), "Guest no.")
        if not no:
            next_no += 1
            no = next_no
        next_no = max(next_no, no)
        g = existing.get(no)
        is_new = g is None
        if is_new:
            g = BookingGuest(booking=booking, order=no)
        for header, field in GUEST_FIELDS.items():
            v = d.get(header)
            if not _text(v):
                continue
            if field in CHOICES:
                v = _choice(v, CHOICES[field], header)
            elif field in NUMBERS:
                v = _int(v, header)
                lo, hi = NUMBERS[field]
                if not lo <= v <= hi:
                    raise ValueError(f"guest {no}: {header} {v} looks wrong")
            else:
                v = _text(v)[:300 if field == "allergies" else 254 if field == "email" else 120 if field == "name" else 20]
                if field == "email":
                    v = v.lower()
                    if "@" not in v:
                        raise ValueError(f"guest {no}: “{v}” isn't an email address")
            setattr(g, field, v)
        if not g.name:
            raise ValueError(f"guest {no} needs a Guest name")
        g.save()
        existing[no] = g
        result.guests_created += is_new
        result.guests_updated += not is_new
    if booking.guests < len(existing):
        booking.guests = len(existing)
        booking.save(update_fields=["guests"])

    lead = existing.get(min(existing)) if existing else None
    user = booking.user
    if lead and (not user.full_name or not user.phone):
        user.full_name = user.full_name or lead.name
        user.phone = user.phone or lead.phone
        user.save(update_fields=["full_name", "phone"])
