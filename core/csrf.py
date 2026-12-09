"""What a guest sees when a form's security check (CSRF) fails (9 Dec 2026).

Django's own answer is a bare "Forbidden (403) CSRF verification failed" page, which a new guest hit while signing in
on a phone. A real attack never needs a friendly page, but a real guest always does, so this view (CSRF_FAILURE_VIEW in
settings) never changes anything; it only decides where the guest goes next:

  * Already signed in on the sign-in pages: the usual cause is a second tap on Verify (or a late one-time-code
    autofill) after the first tap had already signed the guest in, which gives them a new security token. Carry on to
    their account.
  * A token that no longer matches (page open for a long time, signed in or out in another tab, Back button):
    go back to the page the form was on, which now carries a fresh token, with a short note to try again.
  * No CSRF cookie at all (cookies blocked, private tab closed, some in-app browsers): a page that says so, with a
    Try again link, because the note above would need that same cookie to show.
  * Origin / Referer mismatch: almost always a settings problem (DJANGO_CSRF_TRUSTED_ORIGINS, Nginx headers), so it is
    logged as an error and the guest gets the same friendly page.

Chat (JSON) requests get JSON back with a fresh token, so static/js/barfi.js can retry once by itself.
Every failure is logged with its reason, so `journalctl -u soulski-gunicorn | grep "CSRF failed"` explains it.
"""
import logging
from urllib.parse import urlsplit

from django.http import HttpResponseRedirect, JsonResponse
from django.middleware.csrf import REASON_NO_CSRF_COOKIE, get_token
from django.shortcuts import render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

log = logging.getLogger("soulski.csrf")

SIGN_IN_PATHS = ("accounts:login", "accounts:verify", "accounts:resend")


def _token_problem(reason):
    """The token is missing or out of date, but the cookie is there and the request came from this site."""
    return reason.startswith("CSRF token")


def _wants_json(request):
    return "application/json" in (request.content_type or "") or "application/json" in request.headers.get("Accept", "")


def _back(request):
    """The page the form was on (a same-site Referer), else the URL that was posted to."""
    ref = request.headers.get("Referer", "")
    if ref and url_has_allowed_host_and_scheme(ref, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        parts = urlsplit(ref)
        return parts.path + (f"?{parts.query}" if parts.query else "")
    return request.get_full_path()


def csrf_failure(request, reason="", template_name=None):
    level = logging.WARNING if (_token_problem(reason) or reason == REASON_NO_CSRF_COOKIE) else logging.ERROR
    log.log(level, "CSRF failed (%s) %s %s | signed in: %s | Origin: %s | Referer: %s | UA: %s", reason, request.method,
            request.path, request.user.is_authenticated, request.headers.get("Origin", "-"),
            request.headers.get("Referer", "-"), request.headers.get("User-Agent", "-")[:200])

    if _wants_json(request):
        return JsonResponse({"error": "csrf", "csrf": get_token(request),
                             "message": "This page was open a while. Please try again."}, status=403)

    if request.user.is_authenticated and request.path in {reverse(n) for n in SIGN_IN_PATHS}:
        user = request.user
        return HttpResponseRedirect(reverse("accounts:dashboard" if user.profile_complete else "accounts:profile"))

    if _token_problem(reason):
        from django.contrib import messages
        messages.warning(request, "This page had been open a while, so we refreshed it for you. Please try again.")
        return HttpResponseRedirect(_back(request))

    get_token(request)  # sets a fresh cookie on this response, so Try again works if the browser accepts cookies
    return render(request, "403_csrf.html", {"retry": _back(request), "no_cookie": reason == REASON_NO_CSRF_COOKIE},
                  status=403)
