from django.urls import path, reverse_lazy
from django.views.generic import RedirectView

from . import views

app_name = "catalog"

urlpatterns = [
    # the Activities pages were removed (client, 27 Nov 2026): old links land on the festival highlight (The Week) page
    path("activities/", RedirectView.as_view(url=reverse_lazy("catalog:week"), permanent=True), name="activities"),
    path("activities/<slug:slug>/", RedirectView.as_view(url=reverse_lazy("catalog:week"), permanent=True), name="activity"),
    # the Passes page was removed (client, 27 Nov 2026): the pass now lives under Book Now, so old links go there
    path("passes/", RedirectView.as_view(url=reverse_lazy("bookings:builder"), permanent=True, query_string=True), name="packages"),
    path("packages/", RedirectView.as_view(url=reverse_lazy("bookings:builder"), permanent=True, query_string=True)),
    path("stay/", views.stay, name="stay"),
    path("the-week/", views.week, name="week"),
]
