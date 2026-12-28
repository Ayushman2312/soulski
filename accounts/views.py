"""Passwordless sign-in: email -> 6-digit code -> signed in. First sign-in creates the account."""
import logging
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from bookings.models import Booking
from core.tasks import queue, send_otp_email

from .forms import CodeForm, EmailForm, ProfileForm
from .models import EmailOTP, User

log = logging.getLogger(__name__)
SESSION_EMAIL = "otp_email"
SESSION_NEXT = "otp_next"


def _client_ip(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR")
    return (fwd.split(",")[0].strip() if fwd else request.META.get("REMOTE_ADDR")) or None


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return None


def _send_code(request, email):
    """Issue and email a code. Returns an error message, or None on success."""
    if EmailOTP.sent_last_hour(email) >= settings.OTP_MAX_PER_HOUR:
        return "Too many codes requested. Please wait a little and try again."
    last = EmailOTP.latest(email)
    if last and (timezone.now() - last.created_at).total_seconds() < settings.OTP_RESEND_SECONDS:
        wait = int(settings.OTP_RESEND_SECONDS - (timezone.now() - last.created_at).total_seconds())
        return f"A code was just sent. You can ask for a new one in {wait} seconds."
    otp, code = EmailOTP.issue(email, ip=_client_ip(request))
    queue(send_otp_email, email, code)  # sent in the background by Celery, retried if SMTP hiccups
    return None


# never cached (not even by Back / the back-forward cache): a stale copy would post an out-of-date security token
@never_cache
def login_email(request):
    if request.user.is_authenticated:
        return redirect(_safe_next(request, request.GET.get("next")) or "accounts:dashboard")
    form = EmailForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].lower()
        err = _send_code(request, email)
        if err and "just sent" not in err:
            form.add_error("email", err)
        else:
            request.session[SESSION_EMAIL] = email
            nxt = _safe_next(request, request.POST.get("next") or request.GET.get("next"))
            if nxt:
                request.session[SESSION_NEXT] = nxt
            if err:
                messages.info(request, err)
            return redirect("accounts:verify")
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", "")})


@never_cache
def verify(request):
    email = request.session.get(SESSION_EMAIL)
    if not email:
        return redirect("accounts:login")
    form = CodeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        otp = EmailOTP.latest(email)
        if otp is None or not otp.is_live:
            form.add_error("code", "This code has expired. Send a new one below.")
        elif otp.verify_code(form.cleaned_data["code"]):
            user, created = User.objects.get_or_create(email=email)
            if created:
                user.set_unusable_password()
                user.save()
            login(request, user, backend="django.contrib.auth.backends.ModelBackend")
            nxt = request.session.pop(SESSION_NEXT, None)
            request.session.pop(SESSION_EMAIL, None)
            # mid-booking, the guest details step stands in for the profile form
            if (created or not user.profile_complete) and not (nxt or "").startswith(("/book/", "/pass/")):
                messages.success(request, "You're in. Add your name and phone so we can plan your festival.")
                return redirect(f"{_url('accounts:profile')}?{urlencode({'next': nxt})}" if nxt else "accounts:profile")
            messages.success(request, f"Welcome back, {user.first_name}.")
            return redirect(nxt or "accounts:dashboard")
        else:
            left = max(0, settings.OTP_MAX_ATTEMPTS - otp.attempts)
            form.add_error("code", f"That code doesn't match. {left} tries left." if left else "Too many tries. Send a new code below.")
    return render(request, "accounts/verify.html", {"form": form, "email": email, "minutes": settings.OTP_TTL_MINUTES})


def _url(name):
    from django.urls import reverse
    return reverse(name)


@require_POST
def resend(request):
    email = request.session.get(SESSION_EMAIL)
    if not email:
        return redirect("accounts:login")
    err = _send_code(request, email)
    (messages.info if err else messages.success)(request, err or f"A new code is on its way to {email}.")
    return redirect("accounts:verify")


@require_POST
def logout_view(request):
    logout(request)
    messages.info(request, "You're signed out. See you on the snow.")
    return redirect("core:home")


@login_required
def dashboard(request):
    bookings = Booking.objects.filter(user=request.user).prefetch_related("lines__activity", "passes__event_pass").select_related("package")
    return render(request, "accounts/dashboard.html", {"bookings": bookings})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Profile saved.")
        nxt = _safe_next(request, request.POST.get("next") or request.GET.get("next"))
        return redirect(nxt or "accounts:dashboard")
    return render(request, "accounts/profile.html", {"form": form, "next": request.GET.get("next", "")})


@login_required
def booking_detail(request, ref):
    booking = get_object_or_404(Booking.objects.select_related("package").prefetch_related("lines__activity"), ref=ref, user=request.user)
    return render(request, "accounts/booking_detail.html", {"b": booking})
