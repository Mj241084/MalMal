"""Articles through the panel: permissions, the publish gate, the live preview and the image library."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.articles.models import Article, ArticleImage

pytestmark = pytest.mark.django_db
EDIT = ("articles.view_article", "articles.change_article")


def _data(**override) -> dict:
    data = {
        "title": "راهنمای انتخاب یخچال", "excerpt": "خلاصه‌ی مقاله", "body_md": "## سرتیتر\n\nمتن مقاله",
        "slug": "", "seo_title": "", "seo_description": "", "status": "draft", "published_at": "",
    }  # fmt: skip
    return {**data, **override}


def _png() -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8), "white").save(buffer, "PNG")
    return SimpleUploadedFile("a.png", buffer.getvalue(), content_type="image/png")


def test_editing_needs_change_permission(staff_client):
    article = Article.objects.create(title="الف")
    url = reverse("panel:article_edit", args=[article.pk])

    assert staff_client("articles.view_article").get(url).status_code == 403
    assert staff_client(*EDIT, mobile="09129990101").get(url).status_code == 200


def test_publishing_needs_text_and_excerpt_and_stamps_the_date(staff_client):
    article = Article.objects.create(title="الف")
    client = staff_client(*EDIT)
    url = reverse("panel:article_edit", args=[article.pk])

    assert client.post(url, _data(status="published", excerpt="")).status_code == 200  # refused
    article.refresh_from_db()
    assert article.status == Article.STATUS_DRAFT

    assert client.post(url, _data(status="published")).status_code == 302
    article.refresh_from_db()
    assert article.is_live and article.published_at is not None and "<h2" in article.body_html


def test_preview_renders_without_saving(staff_client):
    article = Article.objects.create(title="الف")
    client = staff_client(*EDIT)

    response = client.post(reverse("panel:article_preview", args=[article.pk]), {"body_md": "## سلام"})

    assert "<h2" in response.content.decode()
    article.refresh_from_db()
    assert article.body_md == ""


def test_uploaded_image_keeps_its_real_size(staff_client, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    article = Article.objects.create(title="الف")
    client = staff_client(*EDIT, "articles.add_articleimage")

    client.post(reverse("panel:article_images", args=[article.pk]), {"files": _png()})

    image = ArticleImage.objects.get(article=article)
    assert (image.width, image.height) == (8, 8)


def test_an_image_used_in_the_text_survives_a_delete_request(staff_client):
    article = Article.objects.create(title="الف")
    image = ArticleImage.objects.create(article=article, image="articles/x.webp")
    article.body_md = f"![](img:{image.pk})"
    article.save()
    client = staff_client(*EDIT, "articles.change_articleimage", "articles.delete_articleimage")

    client.post(reverse("panel:article_image_action", args=[article.pk, image.pk, "delete"]))

    assert ArticleImage.objects.filter(pk=image.pk).exists()
