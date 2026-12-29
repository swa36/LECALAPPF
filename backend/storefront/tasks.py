"""Фоновые задачи витрины: пересборка товарных фидов сайта."""

import logging

from celery import shared_task
from django.core.cache import cache

from storefront.feeds import build_site_feeds

logger = logging.getLogger(__name__)

BUILD_LOCK = "storefront:site-feeds:build"
BUILD_LOCK_TIMEOUT = 600


@shared_task(name="storefront.rebuild_site_feeds")
def rebuild_site_feeds() -> int | None:
    """Пересобирает site_yandex.xml и site_google.xml под общим замком Redis."""
    if not cache.add(BUILD_LOCK, 1, BUILD_LOCK_TIMEOUT):
        return None
    try:
        count = build_site_feeds()
        logger.info("Пересобраны товарные фиды сайта: %d предложений", count)
        return count
    except Exception:
        logger.exception("Не удалось собрать товарные фиды сайта")
        raise
    finally:
        cache.delete(BUILD_LOCK)
