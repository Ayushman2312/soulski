from django.urls import path

from . import views

app_name = "bookings"

# Book Now in three pages (client, 28 Nov 2026)
urlpatterns = [
    path("", views.builder, name="builder"),          # 1 · passes and week
    path("extras/", views.extras, name="extras"),     # 2 · accommodation and add-ons
    path("guests/", views.guests, name="guests"),     # 3 · sign in, guest details, book
    path("save/", views.autosave, name="save"),       # steps 1-2 saved as they change
]
