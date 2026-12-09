"""URLs for the landing subdomain (settings.LANDING_HOSTS): the landing page, a few root files, and a redirect to
the main site for everything else. Chosen per request by core.landing.LandingHostMiddleware."""
from django.urls import path, re_path

from core import landing, seo_views

urlpatterns = [
    path("", landing.landing, name="landing"),
    path("robots.txt", landing.robots_txt),
    path("favicon.ico", seo_views.favicon_ico),
    path("apple-touch-icon.png", seo_views.apple_touch_icon),
    path("site.webmanifest", seo_views.webmanifest),
    re_path(r"^.+$", landing.to_main_site),
]
