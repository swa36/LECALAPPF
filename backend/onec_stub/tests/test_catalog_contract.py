import base64
import json

from django.test import TestCase, override_settings

from onec_stub.tests.helpers import RETAIL, StubCatalogMixin
from onec_stub.transport import route_requests_to_stub
from src.lekala_class.class_1C.GetData1C import GetData1C

PREFIX = "/onec-stub/hs/prokopov/"
PRODUCT_KEYS = {"ref_key", "parent_key", "is_folder", "code", "article", "weight_numerator", "description",
                "description_text", "picture_file_key", "additional_attributes", "prices", "in_stock",
                "data_version", "deletion_mark"}


class CatalogContractTest(StubCatalogMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.product = self.add_product("Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)", "B5", with_image=True)
        self.auth = "Basic " + base64.b64encode(b"%s:%s" % (self.login, self.password)).decode()

    @property
    def login(self):
        from django.conf import settings
        return settings.LOGIN_1C.encode()

    @property
    def password(self):
        from django.conf import settings
        return settings.PASSWORD_1C.encode()

    def get(self, path, **params):
        return self.client.get(PREFIX + path, params, HTTP_AUTHORIZATION=self.auth)

    def test_requires_basic_auth(self):
        self.assertEqual(self.client.get(PREFIX + "products").status_code, 401)

    def test_products_page_shape(self):
        data = self.get("products", page=1, page_size=200).json()
        self.assertEqual({k: data[k] for k in ("total", "page", "page_size", "pages")},
                         {"total": 1, "page": 1, "page_size": 200, "pages": 1})
        item = data["items"][0]
        self.assertTrue(PRODUCT_KEYS <= set(item))
        self.assertEqual(item["ref_key"], str(self.product.uuid_1C))
        self.assertEqual(item["parent_key"], str(self.brand.uuid_1C))
        self.assertEqual(item["prices"], [{"price_type_key": RETAIL, "price_name": "Розничная", "price": 1990.0}])
        self.assertEqual(item["additional_attributes"][0]["value"], "BMW")

    def test_reference_lists(self):
        categories = self.get("categories").json()["value"]
        root = next(c for c in categories if c["description"] == "Готовые лекала для оклейки")
        self.assertEqual(root["parent_key"], "00000000-0000-0000-0000-000000000000")
        self.assertEqual(self.get("pricetypes").json()["value"], [{"ref_key": RETAIL, "description": "Розничная"}])
        self.assertEqual(self.get("attributes").json()["value"][0]["description"], "Марка")
        self.assertEqual(self.get("orders-in-shipping").json(), {"value": []})

    def test_client_reads_products_via_stub(self):
        self.add_product("Плёнка для оклейки фар BMW X5 (IV) (2018-2023)", "BX5")
        with route_requests_to_stub():
            items = GetData1C().get_all_products(page_size=1)
        self.assertEqual(sorted(i["code"] for i in items), ["B5", "BX5"])

    def test_product_images_base64(self):
        data = self.get(f"product-images/{self.product.uuid_1C}").json()
        self.assertEqual(data["nomenclature_key"], str(self.product.uuid_1C))
        image = data["images"][0]
        self.assertTrue(image["is_main"])
        with self.product.images.get().image.open("rb") as file:
            self.assertEqual(base64.b64decode(image["data_base64"]), file.read())
        self.assertEqual(set(image), {"file_uuid", "is_main", "data_base64"})

    def test_invalid_uuid_400(self):
        response = self.get("product-images/not-a-uuid")
        self.assertEqual((response.status_code, response.json()["code"]), (400, "INVALID_UUID"))

    @override_settings(ONEC_STUB_ENABLED=False)
    def test_stub_not_served_when_disabled(self):
        self.assertEqual(self.get("products").status_code, 404)
