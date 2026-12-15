import io
import uuid
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from catalog.models import Category, Product, Zone
from onec_stub.tests.helpers import StubCatalogMixin
from onec_stub.transport import route_requests_to_stub
from src.lekala_class.class_1C.GetData1C import GetData1C
from vehicles.models import Applicability, Generation, GenerationImage
from vehicles.tests.fixtures import TEMPLATE, m5_entry, m7_entry


def item_1c(category, applicability=None, version="v2", **extra):
    item = {
        "ref_key": "7e019266-24a4-11ef-8009-00155d46f78d", "data_version": version,
        "parent_key": str(category.uuid_1C), "code": "AIM5", "article": "AIM5",
        "description": "Бронеплёнка фары AITO M5 / M7 комплект", "description_text": "",
        "in_stock": 0, "prices": [], "additional_attributes": [],
    }
    if applicability is not None:
        item["applicability"] = applicability
        item["site_name_template"] = TEMPLATE
    item.update(extra)
    return item


@patch("src.lekala_class.class_1C.ExChange1C.ExChange1C.get_img")
@patch("vehicles.tasks.update_generation_images")
@patch("vehicles.tasks.update_applicability_images")
class ImportTest(TestCase):
    def setUp(self):
        self.category = Category.objects.create(uuid_1C=uuid.uuid4(), name="Лекала для фар")

    def test_import_creates_links_when_version_changes(self, app_images, gen_images, get_img):
        GetData1C().set_catalog_data_stock([item_1c(self.category, [m5_entry(), m7_entry()])])
        product = Product.objects.get(code_1C="AIM5")
        self.assertEqual(product.applicability.count(), 2)
        self.assertEqual(product.site_name_template, TEMPLATE)
        app_images.assert_called_once_with(m5_entry()["id"], m5_entry()["images"])
        self.assertEqual(gen_images.call_count, 1)  # у M7 фото поколения нет и не было

    def test_real_1c_shape_sha1_data_version(self, app_images, gen_images, get_img):
        """У товара с машинами 1С отдаёт data_version — SHA-1 (40 символов), у фото только file_uuid."""
        version = "0123456789abcdef0123456789abcdef01234567"
        images = [{"file_uuid": "33333333-0000-0000-0000-00000000000a", "is_main": True, "order": 1,
                   "version": "a" * 64}]
        entry = m5_entry(images=images, generation_images=[])
        GetData1C().set_catalog_data_stock([item_1c(self.category, [entry], version=version)])
        product = Product.objects.get(code_1C="AIM5")
        self.assertEqual(product.data_version, version)
        self.assertEqual(product.applicability.count(), 1)
        app_images.assert_called_once_with(entry["id"], images)

    def test_import_without_applicability_key_keeps_links(self, *mocks):
        GetData1C().set_catalog_data_stock([item_1c(self.category, [m5_entry()])])
        GetData1C().set_catalog_data_stock([item_1c(self.category, None, version="v3")])
        self.assertEqual(Applicability.objects.count(), 1)

    def test_import_empty_applicability_deletes_links(self, *mocks):
        GetData1C().set_catalog_data_stock([item_1c(self.category, [m5_entry()])])
        GetData1C().set_catalog_data_stock([item_1c(self.category, [], version="v3")])
        self.assertEqual(Applicability.objects.count(), 0)

    def test_zones_from_item(self, *mocks):
        zone = {"id": "55555555-0000-0000-0000-000000000001", "name": "Фары", "order": 1}
        GetData1C().set_catalog_data_stock([item_1c(self.category, [m5_entry()], zones=[zone])])
        self.assertEqual(list(Product.objects.get().zones.values_list("name", flat=True)), ["Фары"])

    def test_vehicle_error_does_not_break_product_import(self, *mocks):
        with patch("vehicles.sync.sync_applicability", side_effect=RuntimeError("boom")):
            GetData1C().set_catalog_data_stock([item_1c(self.category, [m5_entry()])])
        self.assertTrue(Product.objects.filter(code_1C="AIM5").exists())


class FullCycleTest(StubCatalogMixin, TestCase):
    def test_full_cycle_through_stub(self):
        self.add_product("Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)", "B5", with_image=True)
        self.add_product("Плёнка для стоек дверей BMW 5-series (VII) (FL 2020-2023)", "B5S")
        self.add_product("Плёнка для оклейки фар BMW X5 (IV) (2018-2023)", "BX5")
        with route_requests_to_stub():
            first = io.StringIO()
            call_command("sync_vehicles", stdout=first)
            images_before = list(GenerationImage.objects.values_list("pk", "image"))
            second = io.StringIO()
            call_command("sync_vehicles", stdout=second)
        self.assertEqual(Applicability.objects.count(), 3)
        self.assertEqual(Generation.objects.count(), 2)
        self.assertEqual(Zone.objects.count(), 1)
        self.assertEqual(len(images_before), 2)
        self.assertIn("создано 3", first.getvalue())
        self.assertIn("создано 0, изменено 0, удалено 0", second.getvalue())
        self.assertEqual(list(GenerationImage.objects.values_list("pk", "image")), images_before)
