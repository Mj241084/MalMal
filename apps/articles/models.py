"""Article models: the article and its image library (docs/03)."""

from __future__ import annotations

import math

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.articles.render import WORDS_PER_MINUTE, render_body
from apps.catalog.utils import unique_slug
from apps.core.models import TimeStampedModel

# save() always writes these, even for a partial save, so the rendered copy never goes stale.
DERIVED = ("body_html", "toc", "word_count", "slug", "published_at")


class ArticleQuerySet(models.QuerySet):
    def published(self, now=None):
        """Live articles: published status and the publication time has arrived (a later time = scheduled)."""
        return self.filter(status=Article.STATUS_PUBLISHED, published_at__lte=now or timezone.now())


class Article(TimeStampedModel):
    STATUS_DRAFT = "draft"
    STATUS_PUBLISHED = "published"
    STATUS_CHOICES = [(STATUS_DRAFT, "پیش‌نویس"), (STATUS_PUBLISHED, "منتشرشده")]

    title = models.CharField(max_length=200, verbose_name="عنوان")
    slug = models.SlugField(
        max_length=200,
        unique=True,
        allow_unicode=True,
        verbose_name="نشانی",
        error_messages={"unique": "این نشانی برای مقاله‌ی دیگری ثبت شده است"},
    )
    excerpt = models.CharField(max_length=320, blank=True, verbose_name="خلاصه")
    body_md = models.TextField(blank=True, verbose_name="متن")
    body_html = models.TextField(blank=True, editable=False, verbose_name="متن رندرشده")
    toc = models.JSONField(default=list, blank=True, editable=False, verbose_name="فهرست مطالب")
    word_count = models.PositiveIntegerField(default=0, editable=False, verbose_name="تعداد کلمه")
    cover = models.ForeignKey(
        "articles.ArticleImage",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="کاور",
    )
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_DRAFT, verbose_name="وضعیت")
    published_at = models.DateTimeField(null=True, blank=True, db_index=True, verbose_name="زمان انتشار")
    seo_title = models.CharField(max_length=200, blank=True, verbose_name="عنوان سئو")
    seo_description = models.CharField(max_length=320, blank=True, verbose_name="توضیحات سئو")

    objects = ArticleQuerySet.as_manager()

    class Meta:
        verbose_name = "مقاله"
        verbose_name_plural = "مقالات"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "-published_at"], name="article_status_pub_idx")]

    def __str__(self) -> str:
        return self.title

    def get_absolute_url(self) -> str:
        return reverse("articles:detail", args=[self.pk, self.slug])

    @property
    def state(self) -> str:
        """draft | scheduled | live"""
        if self.status != self.STATUS_PUBLISHED:
            return "draft"
        if self.published_at is None or self.published_at > timezone.now():
            return "scheduled"
        return "live"

    @property
    def is_live(self) -> bool:
        return self.state == "live"

    @property
    def reading_minutes(self) -> int:
        return max(1, math.ceil(self.word_count / WORDS_PER_MINUTE))

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = unique_slug(self, self.title, max_length=200)
        images = {image.pk: image for image in self.images.all()} if self.pk else {}
        rendered = render_body(self.body_md, images)
        self.body_html, self.toc, self.word_count = rendered.html, rendered.toc, rendered.words
        if self.status == self.STATUS_PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        if kwargs.get("update_fields") is not None:
            kwargs["update_fields"] = list(dict.fromkeys([*kwargs["update_fields"], *DERIVED]))
        super().save(*args, **kwargs)


class ArticleImage(TimeStampedModel):
    """Image library of one article: WebP renditions plus the size the browser must reserve."""

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="images", verbose_name="مقاله")
    image = models.ImageField(upload_to="articles/", verbose_name="تصویر")
    alt = models.CharField(max_length=200, blank=True, verbose_name="متن جایگزین")
    width = models.PositiveIntegerField(default=0)
    height = models.PositiveIntegerField(default=0)
    widths = models.JSONField(default=dict, blank=True, verbose_name="اندازه‌های ساخته‌شده")

    class Meta:
        verbose_name = "تصویر مقاله"
        verbose_name_plural = "تصاویر مقاله"
        ordering = ["pk"]

    def __str__(self) -> str:
        return self.alt or f"تصویر {self.pk}"

    def srcset(self) -> str:
        if not self.widths:
            return ""
        return ", ".join(
            f"{settings.MEDIA_URL}{path} {width}w"
            for width, path in sorted(self.widths.items(), key=lambda kv: int(kv[0]))
        )

    def largest(self) -> str:
        if not self.widths:
            return self.image.url if self.image else ""
        return f"{settings.MEDIA_URL}{self.widths[max(self.widths, key=int)]}"
