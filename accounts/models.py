"""Guests sign in with their email and a one-time code. No passwords for guests.

Staff accounts (for /admin/) still use a password: create them with
    python manage.py createsuperuser
"""
import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, email, password=None, **extra):
        if not email:
            raise ValueError("Email is required")
        user = self.model(email=self.normalize_email(email).lower(), **extra)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra)


class User(AbstractBaseUser, PermissionsMixin):
    LEVELS = [("", "Not sure yet"), ("never", "Never skied"), ("beginner", "Beginner"), ("intermediate", "Intermediate"), ("advanced", "Advanced"), ("nonskier", "Not skiing, here for the vibe")]

    email = models.EmailField(unique=True)
    full_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=30, blank=True)
    city = models.CharField(max_length=80, blank=True)
    ski_level = models.CharField(max_length=20, choices=LEVELS, blank=True)
    dietary = models.CharField("Dietary needs", max_length=120, blank=True)
    marketing_ok = models.BooleanField("Send me festival updates", default=True)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UserManager()
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        verbose_name = "guest"
        verbose_name_plural = "guests"

    def __str__(self):
        return self.full_name or self.email

    @property
    def first_name(self):
        return (self.full_name or self.email.split("@")[0]).split()[0].title()

    @property
    def profile_complete(self):
        return bool(self.full_name and self.phone)


def _hash(code: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), code.encode(), hashlib.sha256).hexdigest()


class EmailOTP(models.Model):
    email = models.EmailField(db_index=True)
    code_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    used_at = models.DateTimeField(null=True, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "sign-in code"

    @classmethod
    def issue(cls, email, ip=None):
        """Create a fresh code (invalidating older unused ones) and return (otp, plain_code)."""
        email = email.lower()
        cls.objects.filter(email=email, used_at__isnull=True).update(used_at=timezone.now())
        code = "".join(secrets.choice("0123456789") for _ in range(settings.OTP_LENGTH))
        otp = cls.objects.create(email=email, code_hash=_hash(code), ip=ip,
                                 expires_at=timezone.now() + timedelta(minutes=settings.OTP_TTL_MINUTES))
        return otp, code

    @classmethod
    def sent_last_hour(cls, email):
        return cls.objects.filter(email=email.lower(), created_at__gte=timezone.now() - timedelta(hours=1)).count()

    @classmethod
    def latest(cls, email):
        return cls.objects.filter(email=email.lower()).first()

    @property
    def is_live(self):
        return self.used_at is None and timezone.now() < self.expires_at and self.attempts < settings.OTP_MAX_ATTEMPTS

    def verify_code(self, code: str) -> bool:
        if not self.is_live:
            return False
        self.attempts += 1
        ok = hmac.compare_digest(self.code_hash, _hash((code or "").strip()))
        if ok:
            self.used_at = timezone.now()
        self.save(update_fields=["attempts", "used_at"])
        return ok
