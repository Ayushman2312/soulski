from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("highlights/<slug:slug>/", views.highlight, name="highlight"),
    path("about/", views.about, name="about"),
    path("safety/", views.safety, name="safety"),
    path("faq/", views.faq, name="faq"),
    path("contact/", views.contact, name="contact"),
    path("legal/<slug:slug>/", views.legal, name="legal"),
]
