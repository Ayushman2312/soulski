from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from catalog.models import LegalPage


class PageSitemap(Sitemap):
    """The main pages, most important first."""

    PAGES = [  # (url name, priority, change frequency)
        ("core:home", 1.0, "weekly"),
        ("bookings:builder", 0.9, "weekly"),
        ("catalog:week", 0.8, "weekly"),
        ("catalog:stay", 0.7, "monthly"),
        ("core:faq", 0.8, "weekly"),
        ("core:about", 0.6, "monthly"),
        ("core:safety", 0.6, "monthly"),
        ("core:contact", 0.5, "monthly"),
    ]

    def items(self):
        return self.PAGES

    def location(self, item):
        return reverse(item[0])

    def priority(self, item):
        return item[1]

    def changefreq(self, item):
        return item[2]


class HighlightSitemap(Sitemap):
    """The four SOULSKI highlight pages (Adventure, Wellness, Culture, Après Ski)."""
    priority = 0.7
    changefreq = "monthly"

    def items(self):
        from core.views import HIGHLIGHTS
        return [h["slug"] for h in HIGHLIGHTS]

    def location(self, slug):
        return reverse("core:highlight", args=[slug])


class LegalSitemap(Sitemap):
    priority = 0.2
    changefreq = "yearly"

    def items(self):
        return LegalPage.objects.order_by("slug")

    def lastmod(self, obj):
        return obj.updated


SITEMAPS = {"pages": PageSitemap, "highlights": HighlightSitemap, "legal": LegalSitemap}
