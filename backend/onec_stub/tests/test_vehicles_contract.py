import base64
import uuid

from django.conf import settings
from django.test import TestCase

from catalog.models import Category
from onec_stub.tests.helpers import StubCatalogMixin

PREFIX = "/onec-stub/hs/prokopov/"
TZ_KEYS = {"id", "generation_id", "avito_make_id", "avito_model_id", "avito_generation_id", "make", "model",
           "generation", "year_from", "year_to", "in_production", "years", "site_name", "has_images",
           "images", "generation_images"}


class VehiclesContractTest(StubCatalogMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.auth = "Basic " + base64.b64encode(f"{settings.LOGIN_1C}:{settings.PASSWORD_1C}".encode()).decode()
        self.product = self.add_product("Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)", "B5", with_image=True)
        self.other = self.add_product("Плёнка для оклейки фар BMW X5 (IV) (2018-2023)", "BX5")
        glass_root = Category.objects.create(uuid_1C=uuid.uuid4(), name="Защитное стекло экранов")
        self.glass = self.add_product("Защитное стекло экрана BMW 5 вар.4", "G5",
                                      category=Category.objects.create(uuid_1C=uuid.uuid4(), name="BMW", parent=glass_root))

    def get(self, path, **params):
        return self.client.get(PREFIX + path, params, HTTP_AUTHORIZATION=self.auth)

    def items(self):
        return {i["code"]: i for i in self.get("products").json()["items"]}

    def test_products_have_tz_fields(self):
        item = self.items()["B5"]
        self.assertEqual(item["site_name_template"], "Плёнка для оклейки фар {make} {model} ({generation}) ({years})")
        entry = item["applicability"][0]
        self.assertEqual(set(entry), TZ_KEYS)
        self.assertEqual((entry["make"], entry["model"], entry["generation"], entry["years"], entry["avito_make_id"]),
                         ("BMW", "5-series", "VII рестайлинг", "2020-2023", None))
        self.assertEqual(entry["site_name"], "Плёнка для оклейки фар BMW 5-series (VII рестайлинг) (2020-2023)")
        self.assertEqual(entry["has_images"], bool(entry["images"]))
        self.assertEqual(len(entry["generation_images"]), 1)

    def test_unparsed_product_has_empty_applicability(self):
        item = self.items()["G5"]
        self.assertEqual((item["applicability"], item["site_name_template"], item["zones"]), ([], "", []))

    def test_ids_are_stable(self):
        self.assertEqual(self.items()["B5"]["applicability"], self.items()["B5"]["applicability"])

    def test_link_photos_and_empty(self):
        for code, product in (("B5", self.product), ("BX5", self.other)):
            entry = self.items()[code]["applicability"][0]
            expected = 2 if uuid.UUID(entry["id"]).int % 2 == 0 else 0
            self.assertEqual((entry["has_images"], len(entry["images"])), (expected == 2, expected))
            images = self.get(f"product-images/{product.uuid_1C}", applicability=entry["id"]).json()["images"]
            self.assertEqual([i["version"] for i in images], [d["version"] for d in entry["images"]])
            if images:
                self.assertEqual([i["is_main"] for i in images], [True, False])
                self.assertTrue(base64.b64decode(images[0]["data_base64"]).startswith(b"\xff\xd8"))

    def test_product_images_without_param_unchanged(self):
        images = self.get(f"product-images/{self.product.uuid_1C}").json()["images"]
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0]["is_main"])

    def test_generation_images(self):
        entry = self.items()["B5"]["applicability"][0]
        images = self.get(f"generation-images/{entry['generation_id']}").json()["images"]
        self.assertEqual([i["file_uuid"] for i in images], [d["file_uuid"] for d in entry["generation_images"]])
        self.assertTrue(base64.b64decode(images[0]["data_base64"]).startswith(b"\xff\xd8"))
        self.assertEqual(self.get(f"generation-images/{uuid.uuid4()}").json(), {"images": []})

    def test_zones(self):
        zones = self.get("zones").json()["value"]
        self.assertEqual(zones, [{"id": str(self.zone.uuid_1C), "name": "Для фар/фонарей автомобиля", "order": 1}])
        self.assertEqual(self.items()["B5"]["zones"], zones)


class StubDriftTest(StubCatalogMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.auth = "Basic " + base64.b64encode(f"{settings.LOGIN_1C}:{settings.PASSWORD_1C}".encode()).decode()
        kia = Category.objects.create(uuid_1C=uuid.uuid4(), name="KIA", parent=self.zone)
        self.add_product("Плёнка для оклейки фар Kia Rio (IV) (2017-2020)", "R1", category=kia)
        self.add_product("Плёнка для стоек KIA RIO (IV) (2017-)", "R2", category=kia)

    def test_same_generation_has_same_fields_everywhere(self):
        items = {i["code"]: i for i in self.client.get(PREFIX + "products", HTTP_AUTHORIZATION=self.auth).json()["items"]}
        keys = ("generation_id", "make", "model", "generation", "year_from", "year_to", "in_production", "years")
        first, second = ({k: items[c]["applicability"][0][k] for k in keys} for c in ("R1", "R2"))
        self.assertEqual(first, second)
        self.assertEqual((first["make"], first["model"], first["in_production"]), ("Kia", "Rio", True))
