"""Request helpers shared by views."""

from __future__ import annotations

import contextlib
import logging
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from django.conf import settings
from django.http import HttpRequest, HttpResponsePermanentRedirect

logger = logging.getLogger(__name__)
_PERCENT = re.compile(r"%[0-9A-Fa-f]{2}")


def repair_path(path: str) -> str:
    """Comparable, decoded form of a URL path.

    Undoes the two ways a front server hands Django a broken non-ASCII path:
    still percent-encoded (even twice), or UTF-8 bytes read as Latin-1.
    No-op for healthy paths.
    """
    fixed = path
    for _ in range(2):
        if not _PERCENT.search(fixed):
            break
        fixed = unquote(fixed)
    if any(127 < ord(c) < 256 for c in fixed) and all(ord(c) < 256 for c in fixed):
        with contextlib.suppress(UnicodeError):  # a real Latin-1 word such as "café" stays as it is
            fixed = fixed.encode("latin-1").decode("utf-8")
    return unicodedata.normalize("NFC", fixed)


def canonical_redirect(request: HttpRequest, canonical_url: str) -> HttpResponsePermanentRedirect | None:
    """301 to canonical_url, or None when the visitor is already there. Must never be able to loop."""
    target = repair_path(urlsplit(canonical_url).path)
    seen = {
        repair_path(request.path),
        repair_path(
            urlsplit(request.META.get("REQUEST_URI", "")).path
        ),  # what the client really asked (Apache/Passenger)
    }
    if target in seen:
        return None
    query = request.META.get("QUERY_STRING", "")
    return HttpResponsePermanentRedirect(canonical_url + (f"?{query}" if query else ""))


def client_ip(request: HttpRequest) -> str | None:
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    if remote and remote in getattr(settings, "TRUSTED_PROXY_IPS", ()):
        x_real = (request.META.get("HTTP_X_REAL_IP") or "").strip()
        if x_real:
            return x_real
        first = (request.META.get("HTTP_X_FORWARDED_FOR") or "").split(",")[0].strip()
        if first:
            return first
    return remote or None
