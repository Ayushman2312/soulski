from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "catalog"

urlpatterns = [
    path("activities/", views.activities, name="activities"),
    path("activities/<slug:slug>/", views.activity_detail, name="activity"),
    # festival passes, not packages (client, 26 Nov 2026); the old address keeps working
    path("passes/", views.packages, name="packages"),
    path("packages/", RedirectView.as_view(pattern_name="catalog:packages", permanent=True, query_string=True)),
    path("stay/", views.stay, name="stay"),
    path("the-week/", views.week, name="week"),
]
