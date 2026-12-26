import io
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import requests
from django.core.files.storage import default_storage
from django.test import TestCase
from PIL import Image

from reviews.models import Review, ReviewPhoto
from reviews.photos import sync_photos
from reviews.sources import SourceReview, _avito_photos, _wildberries_photos
from reviews.sync import save_reviews
from storefront.tests.factories import MediaMixin, product


def photo_bytes(size=(3000, 1500), gps=True):
    exif = Image.Exif()
    if gps:
        exif.get_ifd(0x8825)[1] = "N"
        exif[0x010F] = "Phone"
    buffer = io.BytesIO()
    Image.new("RGB", size, "blue").save(buffer, "WEBP", exif=exif)
    return buffer.getvalue()


def response(content):
    result = MagicMock(iter_content=lambda size: [content])
    result.__enter__.return_value = result
    return result


class SyncPhotosTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.item = product("Плёнка")
        self.get = self.enterContext(patch("reviews.photos.requests.get", side_effect=lambda *a, **k: response(photo_bytes())))

    def sync(self, photos, rating=5):
        incoming = [SourceReview("1", rating, datetime(2026, 12, 1, tzinfo=UTC), self.item.pk, "Плёнка", "Супер", photos=photos)]
        with self.captureOnCommitCallbacks(execute=True):
            save_reviews("wb", incoming)
            return sync_photos("wb", incoming)

    def test_photo_is_stored_once_small_and_without_exif(self):
        photos = {"a": "https://cdn.example/a/fs.webp"}
        self.assertEqual(self.sync(photos)["photos_added"], 1)
        self.assertEqual(self.sync({"a": "https://other.example/a/fs.webp"})["photos_added"], 0)
        self.assertEqual(self.get.call_count, 1)
        with Image.open(ReviewPhoto.objects.get().image.path) as image:
            self.assertEqual((image.format, image.size, len(image.getexif())), ("JPEG", (1920, 960), 0))

    def test_hidden_photo_stays_hidden_and_removed_one_is_deleted_with_file(self):
        self.sync({"a": "https://cdn.example/a", "b": "https://cdn.example/b"})
        ReviewPhoto.objects.filter(source_key="a").update(is_hidden=True)
        removed = ReviewPhoto.objects.get(source_key="b").image.name
        self.assertEqual(self.sync({"a": "https://cdn.example/a"})["photos_deleted"], 1)
        self.assertTrue(ReviewPhoto.objects.get().is_hidden)
        self.assertFalse(default_storage.exists(removed))

    def test_deleted_review_removes_photo_files(self):
        self.sync({"a": "https://cdn.example/a"})
        name = ReviewPhoto.objects.get().image.name
        with self.captureOnCommitCallbacks(execute=True):
            Review.objects.all().delete()
        self.assertFalse(default_storage.exists(name))

    def test_low_rated_review_photos_are_not_downloaded(self):
        self.assertEqual(self.sync({"a": "https://cdn.example/a"}, rating=3)["photos_added"], 0)
        self.get.assert_not_called()

    def test_broken_photo_does_not_stop_others_and_is_retried(self):
        self.get.side_effect = [requests.ConnectionError("нет связи"), response(b"not an image"), response(photo_bytes())]
        photos = {key: f"https://cdn.example/{key}" for key in "abc"}
        with self.assertLogs("reviews.photos", "WARNING"):
            self.assertEqual(self.sync(photos), {"photos_added": 1, "photos_deleted": 0, "photos_failed": 2})
        self.get.side_effect = lambda *a, **k: response(photo_bytes())
        self.assertEqual(self.sync(photos)["photos_added"], 2)
        self.assertEqual(list(ReviewPhoto.objects.values_list("source_key", flat=True)), ["a", "b", "c"])


class PhotoLinksTests(TestCase):
    def test_wildberries_key_is_uuid(self):
        url = "https://mow-01.geobasket.ru/57eb6d5c/fs.webp"
        self.assertEqual(_wildberries_photos([{"fullSize": url, "miniSize": "x"}]), {"57eb6d5c": url})
        self.assertEqual(_wildberries_photos(None), {})

    def test_avito_takes_largest_size(self):
        sizes = [{"size": "640x480", "url": "https://a/m"}, {"size": "1280x960", "url": "https://a/l"}]
        self.assertEqual(_avito_photos([{"number": 1, "sizes": sizes}, {"number": 2, "sizes": []}]), {"1": "https://a/l"})
