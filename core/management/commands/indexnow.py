"""Tell Bing (and other IndexNow engines) which pages are new or changed, so they are re-crawled within minutes.
Bing's index also feeds Microsoft Copilot and ChatGPT search.

    python manage.py indexnow            # every page in the sitemap
    python manage.py indexnow /passes/   # just these paths

Needs SITE_URL and INDEXNOW_KEY in .env. The key file is served at SITE_URL/<key>.txt.
"""
import json
import urllib.request

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from core.sitemaps import SITEMAPS


class Command(BaseCommand):
    help = "Submit site URLs to IndexNow (Bing, Yandex, Seznam, Naver)."

    def add_arguments(self, parser):
        parser.add_argument("paths", nargs="*", help="Paths to submit, e.g. /passes/ (default: the whole sitemap)")

    def handle(self, *paths, **opts):
        site, key = settings.SITE_URL, settings.INDEXNOW_KEY
        if not site or not key:
            raise CommandError("Set SITE_URL and INDEXNOW_KEY in .env first.")
        paths = opts["paths"] or [
            sm().location(item) if hasattr(sm, "PAGES") else item.get_absolute_url()
            for sm in SITEMAPS.values() for item in sm().items()
        ]
        urls = [site + p for p in paths] + [site + "/llms.txt"]
        body = json.dumps({"host": site.split("//", 1)[1], "key": key, "keyLocation": f"{site}/{key}.txt", "urlList": urls}).encode()
        req = urllib.request.Request("https://api.indexnow.org/indexnow", data=body,
                                     headers={"Content-Type": "application/json; charset=utf-8"})
        with urllib.request.urlopen(req, timeout=20) as r:
            self.stdout.write(self.style.SUCCESS(f"IndexNow: HTTP {r.status}, {len(urls)} URLs submitted"))
