"""Public article pages, scheduling, sitemap, the footer link and the «never stale» rule."""

import importlib
import re
from datetime import timedelta
from pathlib import Path

import pytest
from django.apps import apps as django_apps
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.articles import services
from apps.articles.models import Article, ArticleImage
from apps.core.models import FooterLink

pytestmark = pytest.mark.django_db


def _article(title="راهنمای خرید یخچال", **fields) -> Article:
    return Article.objects.create(
        title=title, excerpt="خلاصه", body_md="## بخش اول\n\nمتن مقاله", status=Article.STATUS_PUBLISHED, **fields
    )


def test_only_live_articles_are_public_and_scheduled_ones_appear_on_time(client):
    live = _article()
    draft = Article.objects.create(title="پیش‌نویس مخفی")
    later = _article("مقاله‌ی آینده", published_at=timezone.now() + timedelta(days=1))

    assert client.get(live.get_absolute_url()).status_code == 200
    assert client.get(draft.get_absolute_url()).status_code == 404
    assert client.get(later.get_absolute_url()).status_code == 404
    listing = client.get(reverse("articles:list")).content.decode()
    assert live.title in listing and draft.title not in listing and later.title not in listing

    Article.objects.filter(pk=later.pk).update(published_at=timezone.now() - timedelta(minutes=1))  # tests may
    assert client.get(later.get_absolute_url()).status_code == 200


def test_article_page_has_one_h1_structured_data_and_redirects_a_wrong_slug(client):
    article = _article()

    body = client.get(article.get_absolute_url()).content.decode()
    assert body.count("<h1") == 1
    assert '"@type": "BlogPosting"' in body and 'rel="canonical"' in body

    response = client.get(f"/articles/{article.pk}/wrong/")
    assert response.status_code == 301 and response["Location"] == article.get_absolute_url()


def test_staff_can_preview_a_draft_but_it_is_never_indexed(client):
    draft = Article.objects.create(title="پیش‌نویس")
    client.force_login(User.objects.create_user("09129990300", password="x", is_staff=True))

    body = client.get(draft.get_absolute_url()).content.decode()

    assert 'content="noindex,nofollow"' in body


def test_sitemap_lists_only_live_articles(client):
    live = _article()
    draft = Article.objects.create(title="پیش‌نویس")

    body = client.get("/sitemap.xml").content.decode()

    assert live.get_absolute_url() in body
    assert draft.get_absolute_url() not in body


def test_the_footer_link_migration_is_idempotent():
    module = importlib.import_module("apps.articles.migrations.0002_footer_link")
    FooterLink.objects.filter(url="/articles/").delete()

    module.add_link(django_apps, None)
    module.add_link(django_apps, None)

    link = FooterLink.objects.get(url="/articles/")
    assert (link.group, link.is_active) == ("guide", True)


def test_changing_an_image_alt_renders_the_article_again():
    article = _article()
    image = ArticleImage.objects.create(article=article, image="articles/x.webp")
    article.body_md = f"![](img:{image.pk})"
    article.save()
    assert 'alt=""' in Article.objects.get(pk=article.pk).body_html

    services.set_image_alt(article, image, "تصویر نمونه")

    assert 'alt="تصویر نمونه"' in Article.objects.get(pk=article.pk).body_html


def test_an_image_used_in_the_text_cannot_be_deleted_and_a_published_article_cannot_be_either():
    article = _article()
    image = ArticleImage.objects.create(article=article, image="articles/x.webp")
    article.body_md = f"![](img:{image.pk})"
    article.save()

    with pytest.raises(services.ArticleError):
        services.delete_image(article, image)
    with pytest.raises(services.ArticleError):
        services.delete_article(article)


def test_the_rendered_copy_is_only_written_by_save():
    """A raw queryset update of the text would leave body_html and the table of contents stale."""
    apps_dir = Path(__file__).resolve().parents[2]
    pattern = re.compile(r"\bArticle\.objects[^\n]*\.update\(")
    offenders = [
        f"{path.relative_to(apps_dir.parent).as_posix()}:{number}"
        for path in apps_dir.rglob("*.py")
        if "/tests/" not in path.as_posix() and "/migrations/" not in path.as_posix()
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if pattern.search(line)
    ]
    assert not offenders, "Use article.save(): " + ", ".join(offenders)
