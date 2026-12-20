"""Отдача товарных фидов сайта: /feeds/yandex.xml и /feeds/google.xml (storefront/feeds.py)."""

import logging

from django.core.cache import cache
from django.http import FileResponse, Http404, HttpResponse

from storefront.feeds import FEED_FILES, build_site_feeds, feed_file, is_fresh

logger = logging.getLogger(__name__)

BUILD_LOCK = "storefront:site-feeds:build"
BUILD_LOCK_TIMEOUT = 600


def _ensure_feed(kind):
    path = feed_file(kind)
    if is_fresh(path):
        return path
    # Собирает один запрос, остальные тем временем получают прежний файл.
    if cache.add(BUILD_LOCK, 1, BUILD_LOCK_TIMEOUT):
        try:
            build_site_feeds()
        except Exception:
            logger.exception("Не удалось собрать товарные фиды сайта")
        finally:
            cache.delete(BUILD_LOCK)
    return path


def site_feed(request, kind):
    if kind not in FEED_FILES:
        raise Http404
    path = _ensure_feed(kind)
    try:
        handle = open(path, "rb")  # noqa: SIM115 — файл закрывает FileResponse
    except FileNotFoundError:
        response = HttpResponse("Фид собирается, повторите запрос позже.", status=503,
                                content_type="text/plain; charset=utf-8")
        response["Retry-After"] = "120"
        return response
    response = FileResponse(handle, content_type="application/xml; charset=utf-8")
    response["Cache-Control"] = "public, max-age=900"
    return response
