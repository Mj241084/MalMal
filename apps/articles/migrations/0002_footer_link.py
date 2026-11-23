"""Seed the «مقالات» footer link. Staff can reorder, hide or delete it from «لینک‌های فوتر» afterwards."""

from django.db import migrations

from apps.core.cache import safe_cache_delete, safe_cache_incr_epoch

URL = "/articles/"


def add_link(apps, schema_editor):
    FooterLink = apps.get_model("core", "FooterLink")
    FooterLink.objects.get_or_create(
        url=URL, defaults={"group": "guide", "title": "مقالات", "sort": 90, "is_active": True}
    )
    # historical models do not run FooterLink.save(), and the footer list is cached for 24 hours
    safe_cache_delete("footer_links")
    safe_cache_incr_epoch()


def remove_link(apps, schema_editor):
    apps.get_model("core", "FooterLink").objects.filter(url=URL).delete()
    safe_cache_delete("footer_links")


class Migration(migrations.Migration):
    dependencies = [("articles", "0001_initial"), ("core", "__latest__")]
    operations = [migrations.RunPython(add_link, remove_link)]
