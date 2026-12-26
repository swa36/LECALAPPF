import logging

from celery import shared_task

from reviews.photos import sync_photos
from reviews.sources import SOURCES
from reviews.sync import save_reviews

logger = logging.getLogger(__name__)


@shared_task(name="reviews.sync_reviews")
def sync_reviews():
    """Площадки независимы: сбой одной не мешает загрузить отзывы другой."""
    results = {}
    for source, load in SOURCES.items():
        try:
            incoming = load()
            results[source] = save_reviews(source, incoming)
            results[source] |= sync_photos(source, incoming)
        except Exception:
            logger.exception("Reviews sync failed: %s", source)
            results[source] = "error"
    return results
