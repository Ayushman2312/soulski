from django import forms
from core.dbtime import SafeDateHierarchy
from core.templatetags.soulski import inr
from django.contrib import admin, messages
from django.db.models import Count
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.urls import path, reverse
from django.utils import timezone
from django.utils.html import format_html

from . import crm, payments
from .forms import EventPassAdminForm
from .models import Booking, BookingActivity, BookingGuest, BookingPass, CRMBooking, EventPass, Payment, PaymentLink, SalesTeamEmail

PAY_COLOURS = {"pending": ("#F1F3EF", "#5F7369"), "submitted": ("#FBF4E2", "#8A6A1F"),
               "approved": ("#E2F2E8", "#2E7D4F"), "rejected": ("#F8E5E1", "#A2412E")}


def _pill(text, key):
    bg, fg = PAY_COLOURS.get(key, PAY_COLOURS["pending"])
    return format_html('<span style="display:inline-block;padding:3px 9px;border-radius:99px;background:{};color:{};font-weight:600;font-size:11.5px;white-space:nowrap">{}</span>', bg, fg, text)


class GuestInline(admin.StackedInline):
    model = BookingGuest
    extra = 0


class LineInline(admin.TabularInline):
    model = BookingActivity
    extra = 0


class PassLineInline(admin.TabularInline):
    model = BookingPass
    extra = 0
    fields = ("event_pass", "qty", "unit_price", "terms")
    readonly_fields = ("terms",)


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    can_delete = False
    fields = ("submitted_at", "amount", "plan", "method", "reference", "screenshot", "status", "reviewed_by", "reviewed_at", "reason", "note")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Screenshot")
    def screenshot(self, obj):
        if not obj.pk or not obj.proof:
            return "-"
        url = reverse("bookings:admin_proof", args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer"><img src="{}" style="height:70px;border:1px solid #ddd;border-radius:4px" alt="Payment screenshot"></a>', url, url)


class PaymentLinkInline(admin.TabularInline):
    model = PaymentLink
    extra = 0
    can_delete = False
    verbose_name_plural = "payment links sent"
    fields = ("created_at", "amount", "sent_to", "sent_by", "expires_at", "link_state", "note")
    readonly_fields = fields

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="State")
    def link_state(self, obj):
        return obj.state if obj.pk else "-"


class PayLinkAdminMixin:
    """Send payment link (3 Dec 2026): a button on every booking row and on the booking page opens a popup in the admin
    asking how much to request; the guest is then emailed a private link to pay that amount (payments.create_link)."""

    def _link_url_name(self):
        return "%s_%s_send_link" % (self.model._meta.app_label, self.model._meta.model_name)

    def get_urls(self):
        return [path("<path:object_id>/send-payment-link/", self.admin_site.admin_view(self.send_link_view),
                     name=self._link_url_name())] + super().get_urls()

    def send_link_view(self, request, object_id):
        if request.method != "POST":
            return JsonResponse({"ok": False, "error": "Use the Send payment link button."}, status=405)
        booking = Booking.objects.filter(pk=object_id).select_related("user").first()
        if not booking or not self.has_change_permission(request, booking):
            return JsonResponse({"ok": False, "error": "You don't have permission to send payment links for this booking."}, status=403)
        raw = (request.POST.get("amount") or "").replace(",", "").replace("₹", "").strip()
        try:
            amount = int(raw)
        except ValueError:
            return JsonResponse({"ok": False, "error": "Enter the amount in rupees, e.g. 30000."}, status=400)
        try:
            link = payments.create_link(booking, amount, request.POST.get("note", ""), request.user.email or request.user.get_username(),
                                        payments.site_base(request))
        except payments.CannotSend as e:
            return JsonResponse({"ok": False, "error": str(e)}, status=400)
        self.log_change(request, booking, f"Sent a payment link for {inr(link.amount)} to {link.sent_to}")
        return JsonResponse({"ok": True, "message": f"Payment link for {inr(link.amount)} emailed to {link.sent_to}.",
                             "expires": f"{timezone.localtime(link.expires_at):%d %b %Y}"})

    @admin.display(description="Passes", ordering="package")
    def booked(self, obj):
        return obj.items_label if obj.is_pass_order else (obj.package or "-")

    @admin.display(description="Payment link")
    def pay_link_button(self, obj):
        return paylink_button(obj, reverse(f"admin:{self._link_url_name()}", args=[obj.pk]))

    def render_change_form(self, request, context, *args, **kwargs):
        obj = context.get("original")
        if obj and obj.pk:
            context["paylink_button"] = paylink_button(obj, reverse(f"admin:{self._link_url_name()}", args=[obj.pk]), big=True)
        return super().render_change_form(request, context, *args, **kwargs)


def paylink_button(b, url, big=False):
    """The Send payment link button; its data feeds the popup (templates/admin/bookings/_paylink_modal.html)."""
    if b.status == Booking.CANCELLED or b.balance <= 0:
        return format_html('<span style="color:#8A9A90;font-size:12px;white-space:nowrap">{}</span>', "Cancelled" if b.status == Booking.CANCELLED else "Paid in full")
    return format_html(
        '<button type="button" class="ssk-paylink{}" data-url="{}" data-ref="{}" data-email="{}" data-total="{}" data-paid="{}" '
        'data-balance="{}" data-deposit="{}" data-review="{}">✉ Send payment link</button>',
        " big" if big else "", url, b.ref, b.user.email, b.total, b.amount_paid, b.balance, b.deposit_due,
        "1" if b.payment_status == Booking.PAY_SUBMITTED else "")


class PassOrderInlinesMixin:
    """A /pass order shows its event passes; a festival booking shows its add-ons."""

    def get_inlines(self, request, obj):
        hide = LineInline if obj and obj.is_pass_order else PassLineInline
        return [i for i in self.inlines if i is not hide]


def _decide(modeladmin, request, queryset, approve):
    base = payments.site_base(request)
    done = 0
    for p in queryset.filter(status=Payment.SUBMITTED):
        ok = payments.approve(p, request.user.email, base) if approve else payments.reject(p, request.user.email, "not_received", "", base)
        done += ok
    verb = "approved" if approve else "rejected"
    modeladmin.message_user(request, f"{done} payment{'s' if done != 1 else ''} {verb}; the guests have been emailed." if done
                            else "Nothing changed: only payments awaiting verification can be decided.", messages.SUCCESS if done else messages.WARNING)


@admin.register(Booking)
class BookingAdmin(PassOrderInlinesMixin, PayLinkAdminMixin, admin.ModelAdmin):
    change_list_template = "admin/bookings/booking/change_list.html"
    change_form_template = "admin/bookings/booking/change_form.html"
    list_display = ("ref", "user", "booked", "week", "room", "occupancy", "guests", "total_display", "paid_display", "payment_pill", "status",
                    "pay_link_button", "created_at")
    list_filter = ("kind", "payment_status", "status", "package", "week", "source")
    list_editable = ("status",)
    search_fields = ("ref", "user__email", "user__full_name", "people__name", "people__phone", "people__email")
    readonly_fields = ("ref", "created_at", "updated_at")
    inlines = [GuestInline, LineInline, PassLineInline, PaymentInline, PaymentLinkInline]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "package", "room").prefetch_related("lines", "passes__event_pass")

    @admin.display(description="Total (₹)")
    def total_display(self, obj):
        return f"{obj.total:,}"

    @admin.display(description="Paid (₹)", ordering="amount_paid")
    def paid_display(self, obj):
        return f"{obj.amount_paid:,}"

    @admin.display(description="Payment", ordering="payment_status")
    def payment_pill(self, obj):
        return _pill(obj.get_payment_status_display(), obj.payment_status)


@admin.register(Payment)
class PaymentAdmin(SafeDateHierarchy, admin.ModelAdmin):
    """Every payment a guest has sent. Decide here too, or from the Approve now / Reject buttons in the email
    (festival bookings only: the email for a /pass order has no buttons, so those are decided here)."""
    list_display = ("booking", "guest", "amount_display", "plan", "method", "reference", "status_pill", "submitted_at", "reviewed_by")
    list_filter = ("status", "method", "plan")
    search_fields = ("booking__ref", "booking__user__email", "reference")
    readonly_fields = ("booking", "amount", "plan", "method", "reference", "screenshot", "submitted_at", "ip", "status", "reviewed_at", "reviewed_by")
    fields = readonly_fields + ("reason", "note")
    actions = ["approve_selected", "reject_selected"]
    date_hierarchy = "submitted_at"

    def has_add_permission(self, request):
        return False

    @admin.display(description="Guest")
    def guest(self, obj):
        return obj.booking.user.email

    @admin.display(description="Amount (₹)", ordering="amount")
    def amount_display(self, obj):
        return f"{obj.amount:,}"

    @admin.display(description="Status", ordering="status")
    def status_pill(self, obj):
        return _pill(obj.get_status_display(), obj.status)

    @admin.display(description="Screenshot")
    def screenshot(self, obj):
        url = reverse("bookings:admin_proof", args=[obj.pk])
        return format_html('<a href="{}" target="_blank" rel="noopener noreferrer"><img src="{}" style="max-height:420px;max-width:100%;border:1px solid #ddd;border-radius:6px" alt="Payment screenshot"></a>', url, url)

    @admin.action(description="Approve selected payments (emails the guests)")
    def approve_selected(self, request, queryset):
        _decide(self, request, queryset, True)

    @admin.action(description="Reject selected payments: not received (emails the guests)")
    def reject_selected(self, request, queryset):
        _decide(self, request, queryset, False)


@admin.register(PaymentLink)
class PaymentLinkAdmin(SafeDateHierarchy, admin.ModelAdmin):
    """Every payment link sent from a booking's Send payment link button."""
    list_display = ("booking", "amount_display", "sent_to", "sent_by", "created_at", "expires_at", "link_state")
    search_fields = ("booking__ref", "sent_to")
    readonly_fields = ("booking", "amount", "note", "sent_to", "sent_by", "created_at", "expires_at", "link_state")
    fields = readonly_fields
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    @admin.display(description="Amount (₹)", ordering="amount")
    def amount_display(self, obj):
        return f"{obj.amount:,}"

    @admin.display(description="State")
    def link_state(self, obj):
        return obj.state


@admin.register(EventPass)
class EventPassAdmin(admin.ModelAdmin):
    """The passes on the /pass page: upload each pass's image here and set its price and terms."""
    form = EventPassAdminForm
    list_display = ("thumb", "name", "price", "max_qty", "is_active", "order")
    list_display_links = ("thumb", "name")
    list_editable = ("price", "is_active", "order")
    readonly_fields = ("preview",)
    fields = ("name", "image", "preview", "price", "max_qty", "terms", "is_active", "order")

    def _img(self, obj, height):
        if not obj.image:
            return "-"
        return format_html('<img src="{}" style="height:{}px;border:1px solid #ddd;border-radius:6px" alt="">', obj.image.url, height)

    @admin.display(description="Image")
    def thumb(self, obj):
        return self._img(obj, 70)

    @admin.display(description="Current image")
    def preview(self, obj):
        return self._img(obj, 320)


@admin.register(SalesTeamEmail)
class SalesTeamEmailAdmin(admin.ModelAdmin):
    """Each active address gets its own 'please verify this payment' email with Approve now / Reject buttons
    (no buttons for a /pass order)."""
    list_display = ("email", "name", "is_active", "added_at")
    list_editable = ("is_active",)
    search_fields = ("email", "name")


# ---------------------------------------------------------------- CRM
class PaymentFilter(admin.SimpleListFilter):
    title = "payment status"
    parameter_name = "payment"

    def lookups(self, request, model_admin):
        counts = dict(Booking.objects.values_list("payment_status").annotate(n=Count("id")))
        return [(k, f"{label} ({counts.get(k, 0)})") for k, label in Booking.PAYMENT_STATUSES]

    def queryset(self, request, queryset):
        return queryset.filter(payment_status=self.value()) if self.value() else queryset


class ImportForm(forms.Form):
    file = forms.FileField(label="Excel file (.xlsx)", widget=forms.ClearableFileInput(attrs={"accept": ".xlsx"}))

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not f.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Please choose an .xlsx file.")
        if f.size > 10 * 1024 * 1024:
            raise forms.ValidationError("Please keep the file under 10 MB.")
        return f


@admin.register(CRMBooking)
class CRMAdmin(PassOrderInlinesMixin, PayLinkAdminMixin, admin.ModelAdmin):
    """The CRM: every booking and its guests. Filter by payment status, export to Excel, import from Excel."""
    change_list_template = "admin/bookings/crmbooking/change_list.html"
    change_form_template = "admin/bookings/booking/change_form.html"
    list_display = ("ref", "lead_name", "account", "phone", "booked", "week", "guests", "total_display", "paid_display",
                    "payment_pill", "status", "pay_link_button", "source", "created_at")
    list_display_links = ("ref", "lead_name")
    list_filter = ("kind", PaymentFilter, "status", "package", "week", "source", ("created_at", admin.DateFieldListFilter))
    search_fields = ("ref", "user__email", "user__full_name", "user__phone", "people__name", "people__phone", "people__email")
    readonly_fields = ("ref", "created_at", "updated_at")
    inlines = [GuestInline, LineInline, PassLineInline, PaymentInline, PaymentLinkInline]
    actions = ["export_selected"]
    list_per_page = 50

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("user", "package", "room").prefetch_related("people", "lines", "passes__event_pass")

    @admin.display(description="Lead guest")
    def lead_name(self, obj):
        g = obj.people.all()[:1]
        return (g[0].name if g else "") or obj.user.full_name or "-"

    @admin.display(description="Account email", ordering="user__email")
    def account(self, obj):
        return obj.user.email

    @admin.display(description="Mobile")
    def phone(self, obj):
        g = obj.people.all()[:1]
        return (g[0].phone if g else "") or obj.user.phone or "-"

    @admin.display(description="Total (₹)")
    def total_display(self, obj):
        return f"{obj.total:,}"

    @admin.display(description="Paid (₹)", ordering="amount_paid")
    def paid_display(self, obj):
        return f"{obj.amount_paid:,}"

    @admin.display(description="Payment", ordering="payment_status")
    def payment_pill(self, obj):
        return _pill(obj.get_payment_status_display(), obj.payment_status)

    # ---- Excel
    def get_urls(self):
        info = self.model._meta.app_label, self.model._meta.model_name
        return [
            path("export/", self.admin_site.admin_view(self.export_view), name="%s_%s_export" % info),
            path("import/", self.admin_site.admin_view(self.import_view), name="%s_%s_import" % info),
        ] + super().get_urls()

    def _xlsx(self, queryset):
        resp = HttpResponse(crm.export_workbook(queryset), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        resp["Content-Disposition"] = f'attachment; filename="soulski-crm-{timezone.localtime():%Y%m%d-%H%M}.xlsx"'
        resp["Cache-Control"] = "no-store"
        return resp

    def export_view(self, request):
        """Export Excel: the bookings in the current list (with its filters and search)."""
        if not self.has_view_permission(request):
            return redirect("admin:index")
        cl = self.get_changelist_instance(request)
        return self._xlsx(cl.get_queryset(request))

    @admin.action(description="Export selected to Excel")
    def export_selected(self, request, queryset):
        return self._xlsx(queryset)

    def import_view(self, request):
        if not self.has_change_permission(request) or not self.has_add_permission(request):
            messages.error(request, "You need permission to add and change CRM records to import.")
            return redirect("admin:bookings_crmbooking_changelist")
        form = ImportForm(request.POST or None, request.FILES or None)
        result = None
        if request.method == "POST" and form.is_valid():
            result = crm.import_workbook(form.cleaned_data["file"])
            if result.created or result.updated:
                messages.success(request, f"Import done: {result.summary}.")
            if result.errors:
                messages.warning(request, f"{len(result.errors)} booking{'s' if len(result.errors) != 1 else ''} skipped. See the list below.")
            if not result.errors:
                return redirect("admin:bookings_crmbooking_changelist")
        ctx = {**self.admin_site.each_context(request), "opts": self.model._meta, "form": form, "result": result,
               "title": "Import CRM from Excel", "columns": crm.COLUMNS}
        return render(request, "admin/bookings/crmbooking/import.html", ctx)

    def changelist_view(self, request, extra_context=None):
        counts = dict(Booking.objects.values_list("payment_status").annotate(n=Count("id")))
        extra_context = {**(extra_context or {}), "pay_counts": [(k, label, counts.get(k, 0)) for k, label in Booking.PAYMENT_STATUSES],
                         "export_query": request.GET.urlencode()}
        return super().changelist_view(request, extra_context)
