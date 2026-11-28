from django.urls import path
from django.views.generic import RedirectView

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("highlights/<slug:slug>/", views.highlight, name="highlight"),
    path("about/", views.about, name="about"),
    # the Safety & promises page was removed (28 Nov 2026): old links go to the home page
    path("safety/", RedirectView.as_view(url="/", permanent=True)),
    path("faq/", views.faq, name="faq"),
    path("contact/", views.contact, name="contact"),
    path("legal/<slug:slug>/", views.legal, name="legal"),
]
