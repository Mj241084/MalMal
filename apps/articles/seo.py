"""Structured data of an article page."""

from __future__ import annotations

from django.conf import settings
from django.templatetags.static import static

from apps.core import seo as core_seo


def article_ld(article, *, url: str, image_url: str, site) -> str:
    logo = settings.SITE_URL + (site.logo_light.url if site.logo_light else static("favicon/icon-512.png"))
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": article.title[:110],
        "description": (article.seo_description or article.excerpt)[:300],
        "inLanguage": "fa-IR",
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "datePublished": article.published_at.isoformat() if article.published_at else "",
        "dateModified": article.updated_at.isoformat(),
        "wordCount": article.word_count,
        "author": {"@type": "Organization", "name": site.store_name, "url": settings.SITE_URL + "/"},
        "publisher": {
            "@type": "Organization",
            "name": site.store_name,
            "logo": {"@type": "ImageObject", "url": logo},
        },
    }
    if image_url:
        data["image"] = [image_url]
    return core_seo.dumps_ld({key: value for key, value in data.items() if value})
