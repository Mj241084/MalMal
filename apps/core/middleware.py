"""Middleware that repairs non-ASCII URL paths mangled by Apache/Passenger."""

from __future__ import annotations

import logging

from apps.core.http import repair_path

logger = logging.getLogger(__name__)
_LOG_LIMIT = 5
_logged = 0


class PathRepairMiddleware:
    """Fix percent-encoded or Latin-1-mojibake PATH_INFO before URL routing runs."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        global _logged
        raw_info = request.path_info
        fixed = repair_path(raw_info)
        if fixed != raw_info:
            if _logged < _LOG_LIMIT:
                _logged += 1
                logger.warning(
                    "PATH_INFO repaired: raw=%r fixed=%r request_uri=%r script_name=%r",
                    raw_info,
                    fixed,
                    request.META.get("REQUEST_URI"),
                    request.META.get("SCRIPT_NAME"),
                )
            request.path_info = fixed
            script_name = request.META.get("SCRIPT_NAME") or ""
            request.path = f"{script_name}/{fixed.lstrip('/')}"
        return self.get_response(request)
