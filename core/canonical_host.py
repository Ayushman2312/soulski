"""One address for the site (11 Dec 2026).

www.socialskiclub.com used to serve every page itself (with a canonical tag pointing at socialskiclub.com), so Google
crawled a second copy of the site and listed its pages under "Alternative page with proper canonical tag". Any www.
host now answers with a permanent redirect to the same path and query on the bare domain, in one hop.
"""
from urllib.parse import urlsplit

from django.conf import settings
from django.http import HttpResponsePermanentRedirect


class CanonicalHostMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        host = request.get_host()
        if host.lower().startswith("www."):
            bare = host[4:]
            site = urlsplit(getattr(settings, "SITE_URL", "") or "")
            # the site's own scheme when the bare host is the site (https in production), else this request's
            scheme = site.scheme if site.netloc and site.netloc.lower() == bare.lower() else request.scheme
            return HttpResponsePermanentRedirect(f"{scheme}://{bare}{request.get_full_path()}")
        return self.get_response(request)
