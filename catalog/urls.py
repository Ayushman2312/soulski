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
    path("accommodation/", views.stay, name="stay"),
    # the page was renamed from Stay to Accommodation (client, 28 Nov 2026): old links still work
    path("stay/", RedirectView.as_view(url=reverse_lazy("catalog:stay"), permanent=True)),
    path("the-week/", views.week, name="week"),
]
