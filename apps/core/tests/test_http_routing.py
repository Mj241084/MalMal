"""Tests for PATH_INFO repair, anti-loop canonical redirects, HEAD requests, short/about URLs, and .env comments."""

from __future__ import annotations

import logging
import os
from urllib.parse import quote

import pytest

from apps.catalog.models import Brand
from apps.core import http as core_http
from apps.core import middleware as core_middleware
from apps.core.models import StaticPage
from config import env as config_env

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("/p/1/ماشین-لباسشویی/", "/p/1/ماشین-لباسشویی/"),
        (f"/p/1/{quote('ماشین-لباسشویی')}/", "/p/1/ماشین-لباسشویی/"),
        (f"/p/1/{quote(quote('ماشین-لباسشویی'))}/", "/p/1/ماشین-لباسشویی/"),
        (f"/p/1/{'ماشین-لباسشویی'.encode().decode('latin-1')}/", "/p/1/ماشین-لباسشویی/"),
        ("/brands/café/", "/brands/café/"),
        ("/brands/bosch/", "/brands/bosch/"),
        ("", ""),
    ],
)
def test_repair_path(raw: str, expected: str):
    assert core_http.repair_path(raw) == expected


def _mangle_modes(url: str) -> tuple[str, str]:
    """Return (percent-encoded, Latin-1 mojibake) versions of a non-ASCII URL path."""
    encoded = quote(url, safe="/")
    mojibake = url.encode("utf-8").decode("latin-1")
    return encoded, mojibake


def test_product_canonical_redirect_and_anti_loop(client, product):
    assert not product.slug.isascii()
    url = product.get_absolute_url()
    encoded, mojibake = _mangle_modes(url)

    assert client.get(url).status_code == 200

    res_encoded = client.get(url, PATH_INFO=encoded)
    assert res_encoded.status_code == 200

    res_mojibake = client.get(url, PATH_INFO=mojibake)
    assert res_mojibake.status_code == 200

    res_wrong = client.get(f"/p/{product.pk}/wrong-slug/?ref=tg&page=2")
    assert res_wrong.status_code == 301
    assert res_wrong["Location"] == f"{url}?ref=tg&page=2"

    res_antiloop = client.get(f"/p/{product.pk}/????/", REQUEST_URI=url)
    assert res_antiloop.status_code == 200


def test_category_canonical_redirect_and_anti_loop(client, child_category):
    assert not child_category.slug.isascii()
    url = child_category.get_absolute_url()
    encoded, mojibake = _mangle_modes(url)

    assert client.get(url).status_code == 200
    assert client.get(url, PATH_INFO=encoded).status_code == 200
    assert client.get(url, PATH_INFO=mojibake).status_code == 200

    res_wrong = client.get(f"/c/{child_category.pk}/wrong-slug/?sort=cheap")
    assert res_wrong.status_code == 301
    assert res_wrong["Location"] == f"{url}?sort=cheap"

    assert client.get(f"/c/{child_category.pk}/????/", REQUEST_URI=url).status_code == 200


def test_article_canonical_redirect_and_anti_loop(client):
    from apps.articles.models import Article

    article = Article.objects.create(
        title="راهنمای انتخاب لباسشویی",
        excerpt="خلاصه",
        body_md="متن",
        status=Article.STATUS_PUBLISHED,
    )
    assert not article.slug.isascii()
    url = article.get_absolute_url()
    encoded, mojibake = _mangle_modes(url)

    assert client.get(url).status_code == 200
    assert client.get(url, PATH_INFO=encoded).status_code == 200
    assert client.get(url, PATH_INFO=mojibake).status_code == 200

    res_wrong = client.get(f"/articles/{article.pk}/wrong/?utm=1")
    assert res_wrong.status_code == 301
    assert res_wrong["Location"] == f"{url}?utm=1"

    assert client.get(f"/articles/{article.pk}/????/", REQUEST_URI=url).status_code == 200


def test_brand_page_with_percent_encoded_path_info(client, caplog):
    from django.urls import reverse

    brand = Brand.objects.create(name_fa="آاگ", slug="آاگ", is_active=True)
    url = reverse("catalog:brand", args=[brand.slug])
    encoded, _ = _mangle_modes(url)
    core_middleware._logged = 0

    with caplog.at_level(logging.WARNING, logger="apps.core.middleware"):
        res = client.get(url, PATH_INFO=encoded)

    assert res.status_code == 200
    assert "PATH_INFO repaired" in caplog.text


def test_head_home_short_urls_and_about_redirect(client, product, child_category):
    from apps.articles.models import Article

    article = Article.objects.create(
        title="مقاله‌ی نمونه",
        excerpt="خلاصه",
        body_md="متن",
        status=Article.STATUS_PUBLISHED,
    )

    assert client.head("/").status_code == 200

    res_p = client.get(f"/p/{product.pk}/")
    assert res_p.status_code == 301 and res_p["Location"] == product.get_absolute_url()

    res_c = client.get(f"/c/{child_category.pk}/")
    assert res_c.status_code == 301 and res_c["Location"] == child_category.get_absolute_url()

    res_a = client.get(f"/articles/{article.pk}/")
    assert res_a.status_code == 301 and res_a["Location"] == article.get_absolute_url()

    StaticPage.objects.filter(slug="about").delete()
    assert client.get("/about/").status_code == 404
    assert client.get("/about-us").status_code == 404

    StaticPage.objects.create(slug="about", title="درباره ما", body="متن", is_active=True)
    res_about = client.get("/about")
    assert res_about.status_code == 301 and res_about["Location"] == "/pages/about/"
    res_about_us = client.get("/about-us/")
    assert res_about_us.status_code == 301 and res_about_us["Location"] == "/pages/about/"


@pytest.mark.django_db(False)
def test_load_dotenv_strips_inline_comments_only_outside_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "\n".join(
            [
                "TEST_PLAIN=true   # inline comment",
                'TEST_QUOTED="value # not a comment"',
                "TEST_SINGLE='val # keep'",
                "TEST_HASH_NO_SPACE=abc#123",
            ]
        ),
        encoding="utf-8",
    )
    for key in ("TEST_PLAIN", "TEST_QUOTED", "TEST_SINGLE", "TEST_HASH_NO_SPACE"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(config_env, "_ENV_LOADED", False)

    config_env.load_dotenv(tmp_path)

    assert os.environ["TEST_PLAIN"] == "true"
    assert os.environ["TEST_QUOTED"] == "value # not a comment"
    assert os.environ["TEST_SINGLE"] == "val # keep"
    assert os.environ["TEST_HASH_NO_SPACE"] == "abc#123"
    assert config_env.get_env_bool("TEST_PLAIN", False) is True
