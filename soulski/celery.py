"""Celery app: sends emails (sign-in codes, booking confirmations, contact messages) in the background.

Run a worker with:  celery -A soulski worker --loglevel=INFO
Without CELERY_BROKER_URL in .env, tasks run immediately in the web process instead (handy locally).
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "soulski.settings")

app = Celery("soulski")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
