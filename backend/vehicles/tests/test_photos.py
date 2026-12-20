"""Фото машины у марки и модели: загружает владелец в админке, 1С их не трогает."""
from io import BytesIO

from django.contrib.admin.sites import site
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import TestCase
from PIL import Image

from lekala_ppf.testing import force_admin_login
from storefront.tests.factories import MediaMixin
from vehicles.models import CarModel, Make
from vehicles.sync import sync_applicability
from vehicles.tests.fixtures import m5_entry, make_product


def png(width, height):
    with BytesIO() as buffer:
        Image.new("RGB", (width, height), "red").save(buffer, format="PNG")
        return ContentFile(buffer.getvalue(), name="Фото машины.png")


class VehiclePhotoTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.make = Make.objects.create(name="AITO", avito_id="17351846", slug="aito")
        self.model = CarModel.objects.create(make=self.make, name="M5", avito_id="17351851", slug="m5")

    def upload(self, owner, width=2000, height=1000):
        owner.photo = png(width, height)
        with self.captureOnCommitCallbacks(execute=True):
            owner.save()
        owner.refresh_from_db()
        return owner.photo.name

    def exists(self, name):
        return self.make.photo.storage.exists(name)

    def test_photo_saved_as_webp_800(self):
        name = self.upload(self.make)

        self.assertTrue(name.startswith("vehicles/makes/photos/aito-"), name)
        self.assertTrue(name.endswith(".webp"), name)
        with self.make.photo.open("rb") as file, Image.open(file) as image:
            self.assertEqual((image.format, image.size), ("WEBP", (800, 400)))

    def test_small_photo_not_enlarged(self):
        self.upload(self.make, 300, 200)

        with self.make.photo.open("rb") as file, Image.open(file) as image:
            self.assertEqual(image.size, (300, 200))

    def test_model_photo_path(self):
        name = self.upload(self.model)

        self.assertTrue(name.startswith("vehicles/models/photos/aito-m5-"), name)

    def test_new_name_each_upload(self):
        first = self.upload(self.make)
        second = self.upload(self.make)

        self.assertNotEqual(first, second)
        self.assertFalse(self.exists(first))
        self.assertTrue(self.exists(second))

    def test_clear_deletes_file(self):
        name = self.upload(self.model)

        self.model.photo = None
        with self.captureOnCommitCallbacks(execute=True):
            self.model.save()

        self.assertFalse(self.exists(name))

    def test_save_without_new_photo_keeps_file(self):
        name = self.upload(self.make)

        self.make.sort_order = 5
        with self.captureOnCommitCallbacks(execute=True):
            self.make.save()
        self.make.refresh_from_db()

        self.assertEqual(self.make.photo.name, name)
        self.assertTrue(self.exists(name))

    def test_delete_record_deletes_file(self):
        name = self.upload(self.model)

        with self.captureOnCommitCallbacks(execute=True):
            self.model.delete()

        self.assertFalse(self.exists(name))

    def test_broken_image_rejected(self):
        self.make.photo = ContentFile(b"not an image", name="x.png")

        with self.assertRaises(ValidationError) as error:
            self.make.full_clean()
            self.make.save()

        self.assertIn("photo", error.exception.message_dict)

    def test_import_keeps_photo(self):
        make_name, model_name = self.upload(self.make), self.upload(self.model)

        sync_applicability(make_product(), [m5_entry()])

        self.make.refresh_from_db()
        self.model.refresh_from_db()
        self.assertEqual((self.make.photo.name, self.model.photo.name), (make_name, model_name))


class VehiclePhotoAdminTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.admin = get_user_model().objects.create_superuser("boss", "boss@example.com", "pass")
        force_admin_login(self.client, self.admin)
        make = Make.objects.create(name="AITO", slug="aito")
        self.model = CarModel.objects.create(make=make, name="M5", slug="m5")

    def test_model_admin_edits_only_photo(self):
        model_admin = site._registry[CarModel]
        request = self.client.get("/").wsgi_request
        request.user = self.admin

        readonly = model_admin.get_readonly_fields(request, self.model)

        self.assertTrue({"make", "name", "avito_id", "slug"} <= set(readonly))
        self.assertNotIn("photo", readonly)
        self.assertFalse(model_admin.has_add_permission(request))
        self.assertFalse(model_admin.has_delete_permission(request, self.model))
        self.assertTrue(model_admin.has_change_permission(request, self.model))

    def test_admin_lists_filter_by_photo(self):
        for url in ("/admin/vehicles/make/", "/admin/vehicles/carmodel/"):
            for value in ("yes", "no"):
                with self.subTest(url=url, value=value):
                    response = self.client.get(url, {"has_photo": value})
                    self.assertEqual(response.status_code, 200)
                    self.assertContains(response, "Фото есть")

    def test_model_change_page_uploads_photo(self):
        url = f"/admin/vehicles/carmodel/{self.model.pk}/change/"
        self.assertEqual(self.client.get(url).status_code, 200)

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, {"photo": png(1600, 900)})

        self.assertEqual(response.status_code, 302)
        self.model.refresh_from_db()
        self.assertTrue(self.model.photo.name.endswith(".webp"))
