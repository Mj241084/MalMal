"""Article write rules shared by the panel and the admin (docs/09 module 10). Never imports the panel (D35)."""

from __future__ import annotations

import logging
import re
from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.db import transaction

from apps.articles import images as image_tools
from apps.articles.models import Article, ArticleImage
from apps.catalog.images import validate_upload
from apps.core.jalali import to_fa_digits
from apps.core.text import normalize_fa

logger = logging.getLogger(__name__)

MAX_IMAGES = 40
IMAGE_MAX_BYTES = 5 * 1024 * 1024
MIN_WIDTH = 800


class ArticleError(Exception):
    """A refusal whose message is safe to show to staff."""


def create_draft(title: str) -> Article:
    return Article.objects.create(title=title, status=Article.STATUS_DRAFT)


def _remove_files(paths: list[str]) -> None:
    for name in paths:
        if not name:
            continue
        try:
            default_storage.delete(name)
        except OSError:
            logger.warning("Could not remove %s", name)


def add_images(article: Article, files) -> tuple[int, list[str], list[str]]:
    """Validate and store uploads. Returns (added, errors, warnings)."""
    added, errors, warnings = 0, [], []
    room = MAX_IMAGES - article.images.count()
    for file in files:
        name = f"«{file.name[:40]}»"
        if room <= 0:
            errors.append(f"سقف {to_fa_digits(MAX_IMAGES)} تصویر پر است")
            break
        try:
            extension, width, _height = validate_upload(file, max_bytes=IMAGE_MAX_BYTES, label="تصویر")
        except ValidationError as exc:
            errors.append(f"{name}: {exc.messages[0]}")
            continue
        file.name = f"{uuid4().hex[:12]}.{extension}"
        created: ArticleImage | None = None
        try:
            created = ArticleImage.objects.create(article=article, image=file)
            image_tools.finalize(created)
        except Exception as exc:
            logger.exception("Article image upload failed (article=%s file=%s)", article.pk, name)
            errors.append(f"{name}: ذخیره‌ی تصویر ممکن نشد ({type(exc).__name__})")
            if created is not None:
                paths = [created.image.name, *created.widths.values()]
                try:
                    created.delete()
                except Exception:
                    logger.exception("Failed cleaning up broken ArticleImage %s", created.pk)
                _remove_files(paths)
            else:
                _remove_files([f"articles/{file.name}"])
            continue
        if width < MIN_WIDTH:
            warnings.append(f"{name}: کمتر از {to_fa_digits(MIN_WIDTH)} پیکسل عرض دارد و در بزرگ‌نمایی نرم دیده می‌شود")
        added += 1
        room -= 1
    return added, errors, warnings


def set_image_alt(article: Article, image: ArticleImage, alt: str) -> None:
    image.alt = normalize_fa(alt)[:200]
    image.save(update_fields=["alt", "updated_at"])
    article.save(update_fields=["updated_at"])  # the rendered text carries the alt: render it again


def set_cover(article: Article, image: ArticleImage) -> None:
    article.cover = image
    article.save(update_fields=["cover", "updated_at"])


def image_in_use(article: Article, image: ArticleImage) -> bool:
    return re.search(rf"img:{image.pk}(?!\d)", article.body_md or "") is not None


def delete_image(article: Article, image: ArticleImage) -> None:
    if image_in_use(article, image):
        raise ArticleError("این تصویر در متن مقاله استفاده شده؛ اول آن را از متن بردارید")
    paths = [image.image.name, *image.widths.values()]
    with transaction.atomic():
        if article.cover_id == image.pk:
            article.cover = None
            article.save(update_fields=["cover", "updated_at"])
        image.delete()
    transaction.on_commit(lambda: _remove_files(paths), robust=True)


def delete_block_reason(article: Article) -> str:
    if article.status == Article.STATUS_PUBLISHED:
        return "مقاله‌ی منتشرشده حذف نمی‌شود؛ اول به پیش‌نویس برگردانید (لینک آن برای مشتری «پیدا نشد» می‌شود)"
    return ""


def delete_article(article: Article) -> None:
    reason = delete_block_reason(article)
    if reason:
        raise ArticleError(reason)
    paths = [name for image in article.images.all() for name in (image.image.name, *image.widths.values())]
    with transaction.atomic():
        article.delete()
    transaction.on_commit(lambda: _remove_files(paths), robust=True)
