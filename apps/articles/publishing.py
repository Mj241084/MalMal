"""Publishing rules (errors block) and SEO hints (warnings only) for articles."""

from __future__ import annotations

from apps.articles.render import IMAGE_IN_SOURCE
from apps.core.jalali import to_fa_digits

TITLE_MAX = 60
DESCRIPTION_MIN, DESCRIPTION_MAX = 70, 160
MIN_WORDS = 300


def publish_errors(*, title, body, excerpt) -> list[str]:
    errors = []
    if not (title or "").strip():
        errors.append("عنوان خالی است")
    if not (body or "").strip():
        errors.append("متن مقاله خالی است")
    if not (excerpt or "").strip():
        errors.append("خلاصه‌ی مقاله را بنویسید؛ در فهرست مقالات و نتیجه‌ی گوگل دیده می‌شود")
    return errors


def seo_hints(article) -> list[str]:
    """What is still weak in the SAVED article. Never blocks publishing."""
    hints = []
    if article.word_count < MIN_WORDS:
        hints.append(f"متن کوتاه است ({to_fa_digits(article.word_count)} کلمه)؛ مقاله‌ی دست‌کم ۳۰۰ کلمه‌ای کامل‌تر است")
    if article.word_count >= MIN_WORDS and not article.toc:
        hints.append("متن سرتیتر ندارد؛ با «سرتیتر» و «زیرسرتیتر» بخش‌بندی کنید")
    if article.cover_id is None:
        hints.append("کاور انتخاب نشده است؛ تصویر اصلی در فهرست و پیش‌نمایش لینک دیده می‌شود")
    elif not article.cover.alt:
        hints.append("کاور متن جایگزین ندارد")
    images = {image.pk: image for image in article.images.all()}
    missing = sum(
        1
        for alt, pk in IMAGE_IN_SOURCE.findall(article.body_md or "")
        if (image := images.get(int(pk))) is not None and not (alt.strip() or image.alt)
    )
    if missing:
        hints.append(f"{to_fa_digits(missing)} تصویر داخل متن متن جایگزین ندارد")
    if "](/" not in (article.body_md or ""):
        hints.append("لینک داخلی (به محصول یا دسته) در متن نیست")
    title = article.seo_title or article.title
    if len(title) > TITLE_MAX:
        hints.append(f"عنوان سئو بیش از {to_fa_digits(TITLE_MAX)} نویسه است و در گوگل بریده می‌شود")
    description = article.seo_description or article.excerpt
    if description and not DESCRIPTION_MIN <= len(description) <= DESCRIPTION_MAX:
        hints.append(
            f"توضیحات سئو بهتر است بین {to_fa_digits(DESCRIPTION_MIN)} تا {to_fa_digits(DESCRIPTION_MAX)} نویسه باشد"
        )
    return hints
