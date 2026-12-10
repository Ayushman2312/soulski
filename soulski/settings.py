"""SOULSKI by Social Ski Club: Django settings.

All secrets and environment-specific values come from environment variables
(loaded from a .env file in the project root). See .env.example.
"""
import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env(key, default=None):
    return os.environ.get(key, default)


def env_bool(key, default=False):
    return str(os.environ.get(key, default)).lower() in {"1", "true", "yes", "on"}


SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,.devtunnels.ms").split(",") if h.strip()]
# Landing page subdomain (core/landing.py): requests for these hosts get soulski/urls_landing.py instead of the site.
# soulski.localhost works locally (browsers send *.localhost to this machine).
LANDING_HOSTS = [h.strip().lower() for h in env("LANDING_HOSTS", "soulski.socialskiclub.com,soulski.localhost").split(",") if h.strip()]
LANDING_URL = env("LANDING_URL", "").rstrip("/")  # e.g. https://soulski.socialskiclub.com (canonical link); empty: from the request
ALLOWED_HOSTS += [h for h in LANDING_HOSTS if h not in ALLOWED_HOSTS]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in env("DJANGO_CSRF_TRUSTED_ORIGINS", "https://*.devtunnels.ms").split(",") if o.strip()]
# A failed form check sends the guest back to the form with a note (core/csrf.py), never a bare 403 page.
CSRF_FAILURE_VIEW = "core.csrf.csrf_failure"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "django.contrib.sitemaps",
    "accounts",
    "catalog",
    "bookings",
    "chatbot",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "core.canonical_host.CanonicalHostMiddleware",  # www. -> the bare domain, one 301 (11 Dec 2026)
    "core.landing.LandingHostMiddleware",  # soulski.socialskiclub.com: the landing page only (9 Dec 2026)
    "core.private_links.PrivateLinksMiddleware",  # payment links: no bots, no indexing, no caching (3 Dec 2026)
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "soulski.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
            ],
        },
    },
]

WSGI_APPLICATION = "soulski.wsgi.application"

# ---------- Database: MySQL in production, SQLite for a quick local preview ----------
if env("DB_ENGINE", "mysql").lower() == "sqlite":
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": env("DB_NAME", "soulski"),
            "USER": env("DB_USER", "root"),
            "PASSWORD": env("DB_PASSWORD", ""),
            "HOST": env("DB_HOST", "127.0.0.1"),
            "PORT": env("DB_PORT", "3306"),
            "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
        }
    }

AUTH_USER_MODEL = "accounts.User"
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "accounts:dashboard"
LOGOUT_REDIRECT_URL = "core:home"

AUTH_PASSWORD_VALIDATORS = []  # guests sign in with an email code; only staff use passwords (admin)

LANGUAGE_CODE = "en-in"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
# In production, collectstatic adds a content hash to every file name (site.3f2a91.css), so browsers
# always get the latest CSS/JS after a deploy while Nginx can cache files for a year.
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage" if DEBUG
                    else "django.contrib.staticfiles.storage.ManifestStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# ---------- Email (SMTP) ----------
# With no EMAIL_HOST set, emails print to the console (handy while testing the OTP login).
EMAIL_HOST = env("EMAIL_HOST", "")
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
    EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "SOULSKI <no-reply@soulski.in>")
TEAM_EMAIL = env("TEAM_EMAIL", "soulski@socialskiclub.com")  # receives booking + contact notifications

# ---------- Payments (UPI QR + bank transfer, verified by the sales team) ----------
# Payment screenshots are kept here, outside static/ and media/, so Nginx never serves them.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))
PAYMENT_UPI_ID = env("PAYMENT_UPI_ID", "tripntonic@axisbank")
PAYMENT_PAYEE_NAME = env("PAYMENT_PAYEE_NAME", "")  # the UPI account's registered name; empty: the organiser name, not shown on the page
# Bank transfer tab. Leave the account number empty to show "details coming soon" instead.
PAYMENT_BANK = {
    "account_name": env("PAYMENT_BANK_ACCOUNT_NAME", ""),
    "bank_name": env("PAYMENT_BANK_NAME", ""),
    "account_number": env("PAYMENT_BANK_ACCOUNT_NUMBER", ""),
    "ifsc": env("PAYMENT_BANK_IFSC", ""),
    "branch": env("PAYMENT_BANK_BRANCH", ""),
    "account_type": env("PAYMENT_BANK_ACCOUNT_TYPE", ""),
}
PAYMENT_LINK_MINUTES = int(env("PAYMENT_LINK_MINUTES", "15"))  # a payment link works this long, once; Pay now in the account opens a new one
PAYMENT_REVIEW_DAYS = 30       # Approve / Reject links in the sales email work for this long
PAYMENT_MAX_UPLOAD_MB = 8      # Nginx allows 10M per request
PAYMENT_UPLOADS_PER_HOUR = 5   # per booking
PAYMENT_UPI_MAX = int(env("PAYMENT_UPI_MAX", "100000"))   # UPI takes at most ₹1,00,000 per payment: above it, bank transfer only
PAYMENT_MIN_CUSTOM = int(env("PAYMENT_MIN_CUSTOM", "1000"))  # smallest "custom amount" a guest can pay
PAYMENT_REQUEST_DAYS = int(env("PAYMENT_REQUEST_DAYS", "7"))  # a payment link emailed from the admin works this long

# ---------- OTP login ----------
OTP_LENGTH = 6
OTP_TTL_MINUTES = int(env("OTP_TTL_MINUTES", "10"))
OTP_MAX_ATTEMPTS = 5
OTP_MAX_PER_HOUR = 5
OTP_RESEND_SECONDS = 60

SESSION_COOKIE_AGE = 60 * 60 * 24 * 30  # stay signed in for 30 days
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")  # Nginx tells Django the visitor used HTTPS
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", False)  # Nginx already redirects http -> https
SECURE_HSTS_SECONDS = int(env("SECURE_HSTS_SECONDS", "0"))  # set to 31536000 once HTTPS works everywhere
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", False)

# ---------- SEO ----------
# The public address of the site, without a trailing slash (e.g. https://soulski.in). Canonical links, Open Graph,
# the sitemap and structured data use it. Empty: taken from each request (fine locally, set it in production).
SITE_URL = env("SITE_URL", "").rstrip("/")
GOOGLE_SITE_VERIFICATION = env("GOOGLE_SITE_VERIFICATION", "")  # Search Console "HTML tag" content value
BING_SITE_VERIFICATION = env("BING_SITE_VERIFICATION", "")  # Bing Webmaster Tools msvalidate.01 content value
INDEXNOW_KEY = env("INDEXNOW_KEY", "")  # 8-128 letters/digits; served at /<key>.txt for Bing/Yandex IndexNow
# The site's own public addresses are always trusted for forms, even if DJANGO_CSRF_TRUSTED_ORIGINS misses one
# (e.g. the www. address): a missing origin there fails every sign-in, so it must never depend on .env alone.
for _url in (SITE_URL, LANDING_URL):
    if _url.startswith("https://"):
        _host = _url.split("://", 1)[1].split("/", 1)[0]
        for _origin in {f"https://{_host}", f"https://{_host.removeprefix('www.')}", f"https://www.{_host.removeprefix('www.')}"}:
            if _origin not in CSRF_TRUSTED_ORIGINS:
                CSRF_TRUSTED_ORIGINS.append(_origin)

# ---------- Barfi chatbot AI (optional) ----------
# Barfi answers from its own rules first. Follow-ups, group/room price questions and questions the rules can't answer go
# to an AI (chatbot/ai.py) with the site's data as the only source and the chat so far. Empty keys: no AI, as before.
AI_PROVIDERS = env("AI_PROVIDERS", "openai,gemini")  # order to try them in; only those with a key are used
AI_TIMEOUT = int(env("AI_TIMEOUT", "25"))  # total seconds (all providers and tries) before the normal reply instead
AI_DAILY_LIMIT = int(env("AI_DAILY_LIMIT", "150"))  # AI answers per day (all guests); then rules only till midnight. 0 = no limit
# OpenAI: key from https://platform.openai.com/api-keys
OPENAI_API_KEY = env("OPENAI_API_KEY", "")
OPENAI_MODEL = env("OPENAI_MODEL", "gpt-5.4-mini")
OPENAI_FALLBACK_MODEL = env("OPENAI_FALLBACK_MODEL", "")
OPENAI_REASONING_EFFORT = env("OPENAI_REASONING_EFFORT", "low")  # dropped automatically for models that don't take it
OPENAI_MAX_TOKENS = int(env("OPENAI_MAX_TOKENS", "2000"))  # includes the model's thinking; answers themselves are short
# Google Gemini: key from https://aistudio.google.com/apikey
GEMINI_API_KEY = env("GEMINI_API_KEY", "") or env("GOOGLE_API_KEY", "")
GEMINI_MODEL = env("GEMINI_MODEL", "gemini-flash-lite-latest")
# Tried when the main model is busy (503) or out of quota (429). Leave empty for no backup.
GEMINI_FALLBACK_MODEL = env("GEMINI_FALLBACK_MODEL", "gemini-flash-latest")
GEMINI_TIMEOUT = int(env("GEMINI_TIMEOUT", "15"))  # used by gemini_check only

# ---------- Celery (background emails) ----------
# Production: Redis on the same server. With no broker set, tasks run immediately (local preview, tests).
CELERY_BROKER_URL = env("CELERY_BROKER_URL", "")
CELERY_TASK_ALWAYS_EAGER = not CELERY_BROKER_URL
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_TIME_LIMIT = 120
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

# ---------- Logs: to the console, which systemd/journald keeps on the server ----------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
    "loggers": {"django": {"handlers": ["console"], "level": "INFO", "propagate": False}},
}
