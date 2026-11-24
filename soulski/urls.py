from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "SOULSKI admin"
admin.site.site_title = "SOULSKI admin"
admin.site.index_title = "Festival content, bookings and guests"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("account/", include("accounts.urls")),
    path("book/", include("bookings.urls")),
    path("api/chat/", include("chatbot.urls")),
    path("", include("catalog.urls")),
    path("", include("core.urls")),
]

handler404 = "core.views.not_found"
