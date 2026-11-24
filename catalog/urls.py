from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("activities/", views.activities, name="activities"),
    path("activities/<slug:slug>/", views.activity_detail, name="activity"),
    path("packages/", views.packages, name="packages"),
    path("stay/", views.stay, name="stay"),
    path("the-week/", views.week, name="week"),
]
