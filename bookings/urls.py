from django.urls import path

from . import pay_views, views

app_name = "bookings"

# Book Now in three pages (client, 28 Nov 2026)
urlpatterns = [
    path("", views.builder, name="builder"),          # 1 · passes and week
    path("extras/", views.extras, name="extras"),     # 2 · accommodation and add-ons
    path("guests/", views.guests, name="guests"),     # 3 · sign in, guest details, Pay now
    path("save/", views.autosave, name="save"),       # steps 1-2 saved as they change
    # payment (29 Nov 2026): private, signed links only
    path("pay/start/<str:ref>/", pay_views.pay_start, name="pay_start"),
    path("pay/link/<str:token>/", pay_views.pay_link, name="pay_link"),  # emailed from the admin (3 Dec 2026)
    path("pay/<str:token>/", pay_views.pay, name="pay"),
    path("pay/<str:token>/qr/", pay_views.pay_qr, name="pay_qr"),
    path("review/<str:token>/", pay_views.review, name="review"),
    path("review/<str:token>/proof/", pay_views.review_proof, name="review_proof"),
    path("proof/<int:pk>/", pay_views.admin_proof, name="admin_proof"),
]
