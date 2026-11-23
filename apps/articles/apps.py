"""Articles: long-form guides and buying advice for readers and search engines."""

from __future__ import annotations

from django.apps import AppConfig


class ArticlesConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.articles"
    verbose_name = "مقالات"
