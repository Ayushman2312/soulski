from django.contrib import admin

from .models import FAQ, Activity, Festival, ItineraryDay, LegalPage, Package, PackingGroup, Partner, Pillar, Promise, RoomType, Stay, TeamMember


@admin.register(Festival)
class FestivalAdmin(admin.ModelAdmin):
    list_display = ("name", "edition", "start_date", "end_date", "places_left", "places_total", "is_sample")


@admin.register(Package)
class PackageAdmin(admin.ModelAdmin):
    list_display = ("name", "price_per_person", "accommodation_price", "presale_price", "deposit_per_person", "stay_deposit_per_person", "stay_optional", "is_popular", "order")
    list_editable = ("price_per_person", "accommodation_price", "presale_price", "deposit_per_person", "stay_deposit_per_person", "is_popular", "order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(RoomType)
class RoomTypeAdmin(admin.ModelAdmin):
    list_display = ("name", "price_per_night", "note", "order")
    list_editable = ("price_per_night", "order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Activity)
class ActivityAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price_per_person", "duration", "is_active", "order")
    list_editable = ("price_per_person", "is_active", "order")
    list_filter = ("category", "is_active")
    search_fields = ("name", "summary", "aliases")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Stay)
class StayAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "location", "distance", "order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(ItineraryDay)
class ItineraryDayAdmin(admin.ModelAdmin):
    list_display = ("week", "number", "date", "title")
    list_filter = ("week",)


@admin.register(FAQ)
class FAQAdmin(admin.ModelAdmin):
    list_display = ("question", "category", "placement", "order", "home_order")
    list_filter = ("placement", "category")
    search_fields = ("question", "answer", "keywords")
    list_editable = ("order",)


@admin.register(TeamMember)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "role", "order")


@admin.register(Partner)
class PartnerAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "confirmed", "order")
    list_editable = ("confirmed", "order")


@admin.register(Promise)
class PromiseAdmin(admin.ModelAdmin):
    list_display = ("title", "kind", "icon", "order")
    list_filter = ("kind",)


@admin.register(LegalPage)
class LegalPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "updated")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(PackingGroup)
class PackingGroupAdmin(admin.ModelAdmin):
    list_display = ("order", "title", "icon")
    list_display_links = ("title",)


@admin.register(Pillar)
class PillarAdmin(admin.ModelAdmin):
    list_display = ("order", "title", "packages")
    list_editable = ("title", "packages")
    list_display_links = ("order",)
