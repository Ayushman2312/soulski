from django.contrib import admin

from .models import Booking, BookingActivity, BookingGuest


class GuestInline(admin.StackedInline):
    model = BookingGuest
    extra = 0


class LineInline(admin.TabularInline):
    model = BookingActivity
    extra = 0


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("ref", "user", "package", "week", "room", "occupancy", "guests", "total_display", "status", "created_at")
    list_filter = ("status", "package", "week")
    list_editable = ("status",)
    search_fields = ("ref", "user__email", "user__full_name")
    readonly_fields = ("ref", "created_at", "updated_at")
    inlines = [GuestInline, LineInline]

    @admin.display(description="Total (₹)")
    def total_display(self, obj):
        return f"{obj.total:,}"
