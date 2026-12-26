"""Копирование фото из отзывов на свой сервер."""
import io
import logging

import requests

from blog.images import IMAGE_SIZE, MAX_FILE_SIZE, ImageError, jpeg_file, open_photo
from reviews.models import Review, ReviewPhoto
from reviews.sources import SourceReview

logger = logging.getLogger(__name__)

TIMEOUT = (5, 20)


def _download(url: str) -> io.BytesIO:
    if not url.startswith("https://"):
        raise ImageError("Адрес фото не https")
    with requests.get(url, timeout=TIMEOUT, stream=True) as response:
        response.raise_for_status()
        content = io.BytesIO()
        for chunk in response.iter_content(64 * 1024):
            content.write(chunk)
            if content.tell() > MAX_FILE_SIZE:
                raise ImageError("Фото слишком большое")
    return content


def _save_photo(review: Review, key: str, url: str, order: int) -> None:
    image, icc = open_photo(_download(url))
    image.thumbnail((IMAGE_SIZE, IMAGE_SIZE))
    photo = ReviewPhoto(review=review, source_key=key, order=order)
    photo.image.save("photo.jpg", jpeg_file(image, icc), save=False)
    try:
        photo.save()
    except Exception:
        photo.image.storage.delete(photo.image.name)
        raise


def sync_photos(source: str, incoming: list[SourceReview]) -> dict[str, int]:
    """Догружает новые фото показываемых отзывов и удаляет те, что покупатель убрал.

    Недоступное фото не мешает остальным: следующая загрузка попробует его снова.
    """
    photos = {item.external_id: item.photos for item in incoming}
    result = {"photos_added": 0, "photos_deleted": 0, "photos_failed": 0}
    reviews = Review.objects.shown().filter(source=source, product__isnull=False, external_id__in=photos)
    for review in reviews.prefetch_related("photos"):
        wanted = photos[review.external_id]
        stored = {photo.source_key: photo for photo in review.photos.all()}
        for key in stored.keys() - wanted.keys():
            stored[key].delete()
            result["photos_deleted"] += 1
        for order, (key, url) in enumerate(wanted.items()):
            if key in stored:
                continue
            try:
                _save_photo(review, key, url, order)
                result["photos_added"] += 1
            except (requests.RequestException, ImageError) as error:
                logger.warning("Review photo skipped: %s %s: %s", source, review.external_id, error)
                result["photos_failed"] += 1
    return result
