"""Celery worker configuration for the optional local ticket dispatcher."""
import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
app = Celery("resolve_ai")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
