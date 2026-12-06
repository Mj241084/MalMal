"""Articles in the panel (docs/09 module 10): list, editor with live preview, image library.

The rules live in apps.articles (services, publishing, render); this module only translates requests (D35).
"""

from __future__ import annotations

from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST, require_safe

from apps.articles import publishing, services
from apps.articles.models import Article
from apps.articles.render import render_body
from apps.core.jalali import to_fa_digits
from apps.core.text import normalize_fa
from apps.panel import audit, htmx
from apps.panel.forms_articles import ArticleCreateForm, ArticleForm
from apps.panel.permissions import panel_view
from apps.panel.views import common

PAGE_SIZE = 25
VIEW, CHANGE = "articles.view_article", "articles.change_article"
STATE_LABELS = {"draft": "پیش‌نویس", "scheduled": "زمان‌بندی‌شده", "live": "منتشرشده"}
STATE_DOTS = {"draft": "status-neutral", "scheduled": "status-info", "live": "status-success"}


# --- list ------------------------------------------------------------------


def _list_context(params, user) -> dict:
    now = timezone.now()
    queryset = Article.objects.select_related("cover")
    text = normalize_fa(params.get("q", ""))[:60]
    if text:
        queryset = queryset.filter(title__icontains=text)
    state = params.get("state") if params.get("state") in STATE_LABELS else ""
    if state == "draft":
        queryset = queryset.exclude(status=Article.STATUS_PUBLISHED)
    elif state == "live":
        queryset = queryset.published(now)
    elif state == "scheduled":
        queryset = queryset.filter(status=Article.STATUS_PUBLISHED).filter(
            Q(published_at__gt=now) | Q(published_at__isnull=True)
        )
    page_obj = Paginator(queryset.order_by("-updated_at", "-pk"), PAGE_SIZE).get_page(params.get("page"))
    filters = {key: value for key, value in (("q", params.get("q", "")), ("state", state)) if value}
    return {
        "page_obj": page_obj,
        "rows": [
            {"article": a, "state": a.state, "label": STATE_LABELS[a.state], "dot": STATE_DOTS[a.state]}
            for a in page_obj.object_list
        ],
        "q": params.get("q", ""),
        "state": state,
        "state_choices": list(STATE_LABELS.items()),
        "qs": urlencode(filters),
        "can_add": user.has_perm("articles.add_article"),
        "can_change": user.has_perm(CHANGE),
    }


@panel_view(VIEW)
@require_safe
def article_list(request):
    context = _list_context(request.GET, request.user)
    if request.htmx and not request.htmx.history_restore_request:
        return render(request, "panel/articles/_list_results.html", context)
    return render(request, "panel/articles/list.html", context)


# --- create ----------------------------------------------------------------


@panel_view(VIEW, "articles.add_article")
@require_http_methods(["GET", "POST"])
def article_new(request):
    form = ArticleCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        article = services.create_draft(form.cleaned_data["title"])
        audit.log(request.user, article, audit.ADDITION, "ساخت پیش‌نویس مقاله")
        htmx.flash(request, "پیش‌نویس ساخته شد؛ متن و عکس‌ها را کامل کنید")
        return redirect("panel:article_edit", pk=article.pk)
    return render(request, "panel/articles/new.html", {"form": form})


# --- editor ----------------------------------------------------------------


def _image_perms(user) -> dict:
    return {
        "can_images": user.has_perm("articles.add_articleimage"),
        "can_images_change": user.has_perm("articles.change_articleimage"),
        "can_images_delete": user.has_perm("articles.delete_articleimage"),
    }


def _editor_context(request, article: Article) -> dict:
    user = request.user
    context = {
        "images": list(article.images.all()),
        "max_images": services.MAX_IMAGES,
        "hints": publishing.seo_hints(article),
        "state_label": STATE_LABELS[article.state],
        "state_dot": STATE_DOTS[article.state],
        "public_url": article.get_absolute_url(),
        "preview_url": reverse("panel:article_preview", args=[article.pk]),
        **_image_perms(user),
    }
    block = services.delete_block_reason(article)
    if block:
        context["delete_hint"] = block if user.has_perm("articles.delete_article") else ""
    else:
        context.update(
            common.delete_context(
                request,
                "articles.delete_article",
                "panel:article_delete",
                article.pk,
                "این پیش‌نویس برای همیشه حذف شود؟",
            )
        )
    return context


@panel_view(VIEW, CHANGE)
@require_http_methods(["GET", "POST"])
def article_edit(request, pk):
    article = get_object_or_404(Article.objects.select_related("cover"), pk=pk)
    return common.form_view(
        request, ArticleForm, article, template="panel/articles/form.html", heading="ویرایش مقاله",
        back="panel:articles", noun="مقاله", extra=_editor_context(request, article),
        after=lambda saved: reverse("panel:article_edit", args=[saved.pk]),
    )  # fmt: skip


@panel_view(VIEW, "articles.delete_article")
@require_POST
def article_delete(request, pk):
    article = get_object_or_404(Article, pk=pk)
    try:
        services.delete_article(article)
    except services.ArticleError as exc:
        htmx.flash(request, str(exc), "error")
        return redirect("panel:article_edit", pk=pk)
    audit.log(request.user, article, audit.DELETION, "حذف پیش‌نویس مقاله")
    htmx.flash(request, "پیش‌نویس حذف شد")
    return redirect("panel:articles")


@panel_view(VIEW, CHANGE)
@require_POST
def article_preview(request, pk):
    """The text as readers will see it; nothing is saved."""
    article = get_object_or_404(Article, pk=pk)
    images = {image.pk: image for image in article.images.all()}
    rendered = render_body(request.POST.get("body_md", "")[:200_000], images)
    return render(request, "panel/articles/_preview.html", {"rendered": rendered})


# --- image library ---------------------------------------------------------


def _gallery(request, article, message="", level="success"):
    if not request.htmx:
        if message:
            htmx.flash(request, message, level)
        return redirect("panel:article_edit", pk=article.pk)
    context = {
        "obj": article,
        "images": list(article.images.all()),
        "max_images": services.MAX_IMAGES,
        **_image_perms(request.user),
    }
    response = render(request, "panel/articles/_gallery.html", context)
    return htmx.toast(response, message, level) if message else response


@panel_view(VIEW, CHANGE, "articles.add_articleimage")
@require_POST
def article_images(request, pk):
    article = get_object_or_404(Article, pk=pk)
    added, errors, warnings = services.add_images(article, request.FILES.getlist("files"))
    if added:
        audit.log(request.user, article, audit.CHANGE, to_fa_digits(f"افزودن {added} تصویر"))
    if errors:
        message, level = "؛ ".join(errors[:2]), "error"
    elif warnings:
        message, level = warnings[0], "warning"
    else:
        message, level = (to_fa_digits(f"{added} تصویر اضافه شد") if added else ""), "success"
    return _gallery(request, article, message, level)


@panel_view(VIEW, CHANGE, "articles.change_articleimage")
@require_POST
def article_image_action(request, pk, image_pk, action):
    article = get_object_or_404(Article.objects.select_related("cover"), pk=pk)
    image = get_object_or_404(article.images, pk=image_pk)
    if action == "alt":
        services.set_image_alt(article, image, request.POST.get("alt", ""))
        return HttpResponse(status=204)
    if action == "cover":
        services.set_cover(article, image)
        return _gallery(request, article, "کاور انتخاب شد")
    if action == "delete":
        if not request.user.has_perm("articles.delete_articleimage"):
            return _gallery(request, article, "اجازه‌ی حذف تصویر را ندارید", "error")
        try:
            services.delete_image(article, image)
        except services.ArticleError as exc:
            return _gallery(request, article, str(exc), "error")
        audit.log(request.user, article, audit.CHANGE, "حذف تصویر")
        return _gallery(request, article, "تصویر حذف شد")
    return _gallery(request, article, "عمل نامعتبر است", "error")
