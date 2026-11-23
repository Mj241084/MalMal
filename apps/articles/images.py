"""Renditions for article images: WebP sizes and the real display size (EXIF rotation applied)."""

from __future__ import annotations

import logging
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageOps

from apps.catalog.images import generate_webp_sizes

logger = logging.getLogger(__name__)


def _display_size(image) -> tuple[int, int]:
    if image.widths:
        path = Path(settings.MEDIA_ROOT) / image.widths[max(image.widths, key=int)]
    else:
        path = Path(image.image.path)
    with Image.open(path) as opened:
        return ImageOps.exif_transpose(opened).size


def finalize(image) -> None:
    try:
        image.widths = generate_webp_sizes(image.image)
        image.width, image.height = _display_size(image)
    except Exception:  # a broken file must not block the upload
        logger.exception("Article image %s could not be processed", image.pk)
        image.widths, image.width, image.height = {}, 0, 0
    image.save(update_fields=["widths", "width", "height", "updated_at"])
