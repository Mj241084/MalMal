"""Articles through the panel: permissions, the publish gate, the live preview and the image library."""

import io
import logging

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.articles import services as article_services
from apps.articles.models import Article, ArticleImage

pytestmark = pytest.mark.django_db
EDIT = ("articles.view_article", "articles.change_article")


def _data(**override) -> dict:
    data = {
        "title": "راهنمای انتخاب یخچال", "excerpt": "خلاصه‌ی مقاله", "body_md": "## سرتیتر\n\nمتن مقاله",
        "slug": "", "seo_title": "", "seo_description": "", "status": "draft", "published_at": "",
    }  # fmt: skip
    return {**data, **override}


def _png(name="a.png", size=(8, 8), mode="RGB") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new(mode, size, "white").save(buffer, "PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


def _jpeg_with_exif(name="photo.jpg", size=(900, 700), orientation: int = 6) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    img = Image.new("RGB", size, "white")
    exif = Image.Exif()
    exif[0x0112] = orientation
    img.save(buffer, "JPEG", exif=exif.tobytes())
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/jpeg")


def _webp(name="pic.webp", size=(900, 900)) -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", size, "white").save(buffer, "WEBP")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/webp")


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


@pytest.mark.parametrize("htmx", [True, False])
def test_article_image_upload_formats_persian_filename_and_limits(staff_client, settings, tmp_path, htmx):
    settings.MEDIA_ROOT = tmp_path
    article = Article.objects.create(title="مقاله")
    client = staff_client(*EDIT, "articles.add_articleimage")
    url = reverse("panel:article_images", args=[article.pk])
    headers = {"HTTP_HX_REQUEST": "true"} if htmx else {}

    # 3 files at once: JPEG with EXIF orientation (900x700 -> transposed 700x900), RGBA PNG, WebP with Persian name
    res = client.post(
        url,
        {
            "files": [
                _jpeg_with_exif("exif.jpg", size=(900, 700), orientation=6),
                _png("آلفا.png", size=(1000, 800), mode="RGBA"),
                _webp("عکس-تست.webp", size=(1000, 800)),
            ]
        },
        **headers,
    )
    assert res.status_code == (200 if htmx else 302)
    assert article.images.count() == 3
    exif_img = article.images.order_by("pk").first()
    # 900x700 EXIF-6 transposes to portrait 700x900; largest generated WebP width is 800 -> height > width
    assert exif_img.width > 0 and exif_img.height > exif_img.width

    # Large image (~4000x3000)
    res_big = client.post(url, {"files": _png("big.png", size=(4000, 3000))}, **headers)
    assert res_big.status_code == (200 if htmx else 302)
    assert article.images.count() == 4

    # Under 800px wide -> succeeds with warning
    res_small = client.post(url, {"files": _png("small.png", size=(400, 400))}, **headers)
    assert res_small.status_code == (200 if htmx else 302)
    if htmx:
        assert "warning" in res_small["HX-Trigger"]
    assert article.images.count() == 5

    # At MAX_IMAGES limit -> returns clean error without 500
    ArticleImage.objects.bulk_create(
        [
            ArticleImage(article=article, image=f"articles/dummy-{i}.webp")
            for i in range(article_services.MAX_IMAGES - 5)
        ]
    )
    res_full = client.post(url, {"files": _png("overflow.png")}, **headers)
    assert res_full.status_code == (200 if htmx else 302)
    if htmx:
        assert "error" in res_full["HX-Trigger"]
    assert article.images.count() == article_services.MAX_IMAGES


def test_article_image_upload_storage_or_finalize_oserror_never_500_or_orphans(
    staff_client, settings, tmp_path, monkeypatch, caplog
):
    settings.MEDIA_ROOT = tmp_path
    article = Article.objects.create(title="مقاله")
    client = staff_client(*EDIT, "articles.add_articleimage")
    url = reverse("panel:article_images", args=[article.pk])

    def boom_finalize(_image):
        raise OSError("disk full")

    monkeypatch.setattr(article_services.image_tools, "finalize", boom_finalize)
    with caplog.at_level(logging.ERROR, logger="apps.articles.services"):
        res = client.post(url, {"files": _png("bad.png")}, HTTP_HX_REQUEST="true")

    assert res.status_code == 200
    assert "error" in res["HX-Trigger"]
    assert "OSError" in res["HX-Trigger"]
    assert not article.images.exists()
    assert not list((tmp_path / "articles").glob("*")) if (tmp_path / "articles").exists() else True
    assert any("Article image upload failed" in rec.message for rec in caplog.records)

    def boom_save(self, *args, **kwargs):
        raise OSError("permission denied")

    monkeypatch.setattr(ArticleImage, "save", boom_save)
    caplog.clear()
    with caplog.at_level(logging.ERROR, logger="apps.articles.services"):
        res2 = client.post(url, {"files": _png("bad2.png")}, HTTP_HX_REQUEST="true")

    assert res2.status_code == 200
    assert "error" in res2["HX-Trigger"]
    assert not article.images.exists()
    assert any("Article image upload failed" in rec.message for rec in caplog.records)
