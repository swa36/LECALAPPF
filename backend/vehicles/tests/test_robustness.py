"""Тесты к замечаниям финального ревью ветки."""
import base64
import io
import os
import shutil
import tempfile
import uuid
from unittest.mock import patch

from django.conf import settings
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from PIL import Image

from catalog.models import Category, Product
from catalog.tests import ONE_PX_PNG
from src.lekala_class.class_1C.GetData1C import GetData1C
from vehicles.images import sync_owner_images, to_webp
from vehicles.models import Applicability
from vehicles.sync import sync_applicability
from vehicles.tests.fixtures import M5_LINK, m5_entry, m7_entry, make_product
from vehicles.tests.test_images import descriptors, full
from vehicles.tests.test_import import item_1c


class MediaMixin:
    def setUp(self):
        super().setUp()
        self.media = tempfile.mkdtemp()
        self.override = override_settings(MEDIA_ROOT=self.media)
        self.override.enable()

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.media, ignore_errors=True)
        super().tearDown()


@patch("src.lekala_class.class_1C.ExChange1C.ExChange1C.get_img")
@patch("vehicles.tasks.update_generation_images")
@patch("vehicles.tasks.update_applicability_images")
class FailedSyncRetriedTest(TestCase):
    def test_failed_vehicle_sync_resets_data_version(self, *mocks):
        category = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар")
        with patch("vehicles.sync.sync_applicability", side_effect=RuntimeError("boom")):
            GetData1C().set_catalog_data_stock([item_1c(category, [m5_entry()])])
        self.assertEqual(Product.objects.get(code_1C="AIM5").data_version, "")


class ConcurrencyTest(MediaMixin, TestCase):
    def test_sync_takes_advisory_lock(self):
        with CaptureQueriesContext(connection) as queries:
            sync_applicability(make_product(), [m5_entry()])
        self.assertTrue(any("pg_advisory_xact_lock" in q["sql"] for q in queries.captured_queries))

    def test_owner_images_locked_and_rechecked(self):
        product = make_product()
        sync_applicability(product, [m5_entry()])
        link = Applicability.objects.get(uuid_1C=M5_LINK)
        with CaptureQueriesContext(connection) as queries:
            sync_owner_images(link, descriptors(), lambda: full(descriptors()))
        self.assertTrue(any("FOR UPDATE" in q["sql"] for q in queries.captured_queries))

    def test_vehicle_tasks_routed_to_images_queue(self):
        routes = settings.CELERY_TASK_ROUTES
        self.assertEqual(routes["vehicles.tasks.update_applicability_images"], {"queue": "images"})
        self.assertEqual(routes["vehicles.tasks.update_generation_images"], {"queue": "images"})


class FilesTest(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.product = make_product()
        sync_applicability(self.product, [m5_entry()])
        self.link = Applicability.objects.get(uuid_1C=M5_LINK)
        with self.captureOnCommitCallbacks(execute=True):
            sync_owner_images(self.link, descriptors(), lambda: full(descriptors()))
        self.paths = [img.image.path for img in self.link.images.all()]

    def test_failed_write_keeps_old_files(self):
        with self.captureOnCommitCallbacks(execute=True), \
                patch("vehicles.images.ContentFile", side_effect=OSError("диск заполнен")):
            changed = sync_owner_images(self.link, descriptors(version_a="a2"), lambda: full(descriptors(version_a="a2")))
        self.assertFalse(changed)
        self.assertEqual(self.link.images.count(), 2)
        self.assertTrue(all(os.path.exists(p) for p in self.paths))

    def test_replaced_files_removed_after_commit(self):
        with self.captureOnCommitCallbacks(execute=True):
            sync_owner_images(self.link, descriptors(version_a="a2"), lambda: full(descriptors(version_a="a2")))
        self.assertFalse(any(os.path.exists(p) for p in self.paths))
        self.assertTrue(all(os.path.exists(img.image.path) for img in self.link.images.all()))

    def test_deleted_link_removes_files(self):
        with self.captureOnCommitCallbacks(execute=True):
            sync_applicability(self.product, [])
        self.assertFalse(any(os.path.exists(p) for p in self.paths))


class BrokenEntryTest(TestCase):
    def test_broken_entry_keeps_existing_link(self):
        product = make_product()
        sync_applicability(product, [m5_entry(), m7_entry()])
        result = sync_applicability(product, [m5_entry(), m7_entry(year_from=None)])
        self.assertEqual((result.skipped, result.deleted), (1, 0))
        self.assertEqual(product.applicability.count(), 2)


class ExifTest(TestCase):
    def test_exif_orientation_applied(self):
        image = Image.new("RGB", (40, 20), "red")
        exif = image.getexif()
        exif[0x0112] = 6  # повернуть на 90° по часовой
        raw = io.BytesIO()
        image.save(raw, format="JPEG", exif=exif.tobytes())
        result = Image.open(io.BytesIO(to_webp(raw.getvalue())))
        self.assertEqual(result.size, (20, 40))
