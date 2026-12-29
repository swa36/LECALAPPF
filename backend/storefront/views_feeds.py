"""Отдача товарных фидов сайта: /feeds/yandex.xml и /feeds/google.xml (storefront/feeds.py)."""

import logging

from django.core.cache import cache
from django.http import FileResponse, Http404, HttpResponse

from storefront.feeds import FEED_FILES, build_site_feeds, feed_file, is_fresh
from storefront.tasks import BUILD_LOCK, BUILD_LOCK_TIMEOUT, rebuild_site_feeds

logger = logging.getLogger(__name__)

ENQUEUE_LOCK = "storefront:site-feeds:enqueue"
ENQUEUE_LOCK_TIMEOUT = 300


def _ensure_feed(kind):
    path = feed_file(kind)
    if is_fresh(path):
        return path
    # Если файл уже есть на диске, не блокируем воркер Gunicorn и роботов: отдаём прежний
    # и запускаем пересборку асинхронно в Celery.
    if path.exists():
        if cache.add(ENQUEUE_LOCK, 1, ENQUEUE_LOCK_TIMEOUT):
            try:
                rebuild_site_feeds.delay()
            except Exception:
                logger.warning("Не удалось поставить задачу пересборки фидов в Celery; соберём позже", exc_info=True)
                cache.delete(ENQUEUE_LOCK)
        return path
    # Первая сборка, когда файла ещё нет: строит один запрос под замком.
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
