from django.contrib import admin

from apps.articles.models import Article


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "status", "published_at", "word_count", "updated_at")
    list_filter = ("status",)
    search_fields = ("title", "slug")
    readonly_fields = ("word_count", "created_at", "updated_at")
    fields = (
        "title", "slug", "excerpt", "body_md", "status", "published_at", "seo_title", "seo_description",
        "word_count", "created_at", "updated_at",
    )  # fmt: skip
