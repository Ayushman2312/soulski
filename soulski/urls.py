from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.urls import include, path
from django.views.decorators.cache import cache_page

from core import seo_views
from core.sitemaps import SITEMAPS

admin.site.site_header = "SOULSKI admin"
admin.site.site_title = "SOULSKI admin"
admin.site.index_title = "Festival content, bookings and guests"

urlpatterns = [
    # files crawlers, AI assistants and browsers look for at the root
    path("robots.txt", seo_views.robots_txt),
    path("llms.txt", seo_views.llms_txt, name="llms"),
    path("sitemap.xml", cache_page(3600)(sitemap), {"sitemaps": SITEMAPS}, name="django.contrib.sitemaps.views.sitemap"),
    path("site.webmanifest", seo_views.webmanifest),
    path("favicon.ico", seo_views.favicon_ico),
    path("apple-touch-icon.png", seo_views.apple_touch_icon),
    path("apple-touch-icon-precomposed.png", seo_views.apple_touch_icon),
    path("<slug:key>.txt", seo_views.indexnow_key),
    path("admin/", admin.site.urls),
    path("account/", include("accounts.urls")),
    path("book/", include("bookings.urls")),
    path("pass/", include("bookings.pass_urls")),  # event passes, apart from the festival (28 Dec 2026)
    path("api/chat/", include("chatbot.urls")),
    path("", include("catalog.urls")),
    path("", include("core.urls")),
]

handler404 = "core.views.not_found"
