"""Article forms of the panel (docs/09 module 10)."""

from __future__ import annotations

from django import forms

from apps.articles import publishing
from apps.articles.models import Article
from apps.articles.render import normalize_source
from apps.core.forms import FieldErrorAttrsMixin
from apps.core.jalali_admin import JalaliDateWidget
from apps.core.jalali_forms import JalaliDateTimeField
from apps.core.text import normalize_fa
from apps.core.widgets import FaTextarea, FaTextInput
from apps.panel.forms_catalog import clean_slug_value
from apps.panel.forms_marketing import PanelForm

BODY_MAX = 200_000


class ArticleCreateForm(FieldErrorAttrsMixin, forms.Form):
    title = forms.CharField(
        label="عنوان", max_length=200, widget=FaTextInput(attrs={"class": "input w-full", "data-autofocus": "1"})
    )

    def clean_title(self) -> str:
        return normalize_fa(self.cleaned_data["title"])


class ArticleForm(PanelForm):
    normalized = ("title", "excerpt", "seo_title", "seo_description")
    field_order = ["title", "excerpt", "body_md", "slug", "seo_title", "seo_description", "status", "published_at"]
    slug = forms.CharField(
        label="نشانی",
        required=False,
        max_length=200,
        widget=forms.TextInput(attrs={"dir": "ltr", "autocomplete": "off", "class": "input w-full text-end latin"}),
        help_text="خالی = ساخت خودکار از عنوان. بعد از انتشار، لینک قبلی با ریدایرکت ۳۰۱ به نشانی تازه می‌رود",
    )
    published_at = JalaliDateTimeField(
        required=False,
        label="تاریخ انتشار",
        widget=JalaliDateWidget(attrs={"class": "input w-full num"}),
        help_text="خالی = لحظه‌ی انتشار. فقط روز انتخاب می‌شود (ساعت ۰۰:۰۰)؛ روز آینده یعنی زمان‌بندی و مقاله همان روز خودکار منتشر می‌شود",
    )

    class Meta:
        model = Article
        fields = ["title", "excerpt", "body_md", "slug", "seo_title", "seo_description", "status", "published_at"]
        labels = {
            "title": "عنوان",
            "excerpt": "خلاصه",
            "body_md": "متن مقاله",
            "seo_title": "عنوان سئو",
            "seo_description": "توضیحات سئو",
            "status": "وضعیت",
        }
        help_texts = {
            "excerpt": "در فهرست مقالات و زیر عنوان نمایش داده می‌شود و اگر توضیحات سئو خالی باشد در گوگل می‌آید",
            "seo_title": "خالی = همان عنوان مقاله",
            "seo_description": "خالی = همان خلاصه",
        }
        widgets = {
            "title": FaTextInput(),
            "excerpt": FaTextarea(attrs={"rows": 3, "maxlength": "320"}),
            # ASCII on purpose: Markdown needs «1.» for numbered lists; the page shows Persian digits (D30)
            "body_md": forms.Textarea(attrs={"rows": 24, "class": "textarea w-full leading-8", "data-md-target": "1"}),
            "seo_title": FaTextInput(attrs={"maxlength": "200"}),
            "seo_description": FaTextarea(attrs={"rows": 2, "maxlength": "320"}),
        }

    def clean_slug(self) -> str:
        return clean_slug_value(self, self.cleaned_data.get("slug"), 200)

    def clean_body_md(self) -> str:
        body = normalize_source(self.cleaned_data.get("body_md"))
        if len(body) > BODY_MAX:
            raise forms.ValidationError("متن بیش‌ازحد طولانی است")
        return body

    def clean_published_at(self):
        # clearing the field on an article that already has a date must not move it to "now"
        return self.cleaned_data.get("published_at") or self.instance.published_at

    def clean_excerpt(self) -> str:
        return " ".join(self.cleaned_data["excerpt"].split())

    def clean_seo_description(self) -> str:
        return " ".join(self.cleaned_data["seo_description"].split())

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("status") == Article.STATUS_PUBLISHED:
            for message in publishing.publish_errors(
                title=cleaned.get("title"), body=cleaned.get("body_md"), excerpt=cleaned.get("excerpt")
            ):
                self.add_error(None, message)
        return cleaned
