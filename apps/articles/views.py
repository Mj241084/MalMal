"""Public article pages: list and detail. No cache layer: one indexed query per page."""

from __future__ import annotations

from django.conf import settings
from django.core.paginator import Paginator
from django.http import Http404, HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_safe

from apps.articles import seo as article_seo
from apps.articles.models import Article
from apps.core import seo
from apps.core.http import canonical_redirect
from apps.core.models import SiteSettings

PAGE_SIZE = 12
RELATED = 3


@require_safe
def article_list(request: HttpRequest) -> HttpResponse:
    queryset = Article.objects.published().select_related("cover").order_by("-published_at", "-pk")
    paginator = Paginator(queryset, PAGE_SIZE)
    page_obj = paginator.get_page(request.GET.get("page"))
    context = {"page_obj": page_obj, "querystring": ""}
    if request.htmx and not request.htmx.history_restore_request:
        response = render(request, "partials/_article_results.html", context)
        response["Cache-Control"] = "private, no-store"
        return response

    list_url = reverse("articles:list")
    breadcrumbs = [{"name": "مقالات", "url": None}]
    context.update(
        breadcrumbs=breadcrumbs,
        breadcrumb_ld=seo.breadcrumb_ld(breadcrumbs),
        canonical_url=settings.SITE_URL + list_url + (f"?page={page_obj.number}" if page_obj.number > 1 else ""),
        noindex=not page_obj.object_list,
    )
    return render(request, "pages/article_list.html", context)


@require_safe
def article_detail(request: HttpRequest, pk: int, slug: str) -> HttpResponse:
    article = get_object_or_404(Article.objects.select_related("cover"), pk=pk)
    if not article.is_live and not request.user.is_staff:
        raise Http404
    if (response := canonical_redirect(request, article.get_absolute_url())) is not None:
        return response

    site = SiteSettings.get_solo()
    canonical = settings.SITE_URL + article.get_absolute_url()
    cover = article.cover
    breadcrumbs = [{"name": "مقالات", "url": reverse("articles:list")}, {"name": article.title, "url": None}]
    related = list(
        Article.objects.published()
        .exclude(pk=article.pk)
        .select_related("cover")
        .order_by("-published_at", "-pk")[:RELATED]
    )
    show_updated = bool(article.published_at and (article.updated_at - article.published_at).days >= 1)
    return render(
        request,
        "pages/article.html",
        {
            "article": article,
            "cover": cover,
            "toc": article.toc,
            "live": article.is_live,
            "related": related,
            "show_updated": show_updated,
            "share_url": canonical,
            "canonical_url": canonical,
            "breadcrumbs": breadcrumbs,
            "breadcrumb_ld": seo.breadcrumb_ld(breadcrumbs),
            "article_ld": article_seo.article_ld(
                article, url=canonical, image_url=settings.SITE_URL + cover.largest() if cover else "", site=site
            ),
        },
    )
