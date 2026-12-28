from django.urls import path

from . import pass_views

app_name = "passes"

# The event passes page (client, 28 Dec 2026): same design and payment flow as Book Now, its own passes
urlpatterns = [
    path("", pass_views.choose, name="choose"),             # 1 · passes: image, price, quantity
    path("details/", pass_views.details, name="details"),   # 2 · sign in, name + number + age, terms, Pay now
    path("image/<str:name>", pass_views.image, name="image"),
]
