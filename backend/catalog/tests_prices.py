"""Цены из 1С: типы цен и загрузка цен товара не должны ронять обмен."""
from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase

from catalog.models import Category, Prices, Product, TypePrices
from lekala_ppf.testing import force_admin_login
from src.lekala_class.class_1C.GetData1C import GetData1C

RETAIL = "e57af511-4c46-11ec-a9c8-f8cab8387a55"
WHOLESALE = "e57af512-4c46-11ec-a9c8-f8cab8387a55"
UNKNOWN = "e57af513-4c46-11ec-a9c8-f8cab8387a55"
PRODUCT = "7e019266-24a4-11ef-8009-00155d46f78d"


class SetTypePriceTest(TestCase):
    def setUp(self):
        self.data = GetData1C()

    def _load(self, *types):
        payload = {"value": [{"ref_key": key, "description": name} for key, name in types]}
        with patch.object(self.data, "get_type_price", return_value=payload):
            self.data.set_type_price()

    def test_unknown_type_does_not_stop_exchange(self):
        self._load((RETAIL, "Розничная"), (UNKNOWN, "Мелкий опт"))
        self.assertEqual(TypePrices.objects.get(uuid_1C=RETAIL).suffix, "retail_price")
        unknown = TypePrices.objects.get(uuid_1C=UNKNOWN)
        self.assertEqual(unknown.type_price, "Мелкий опт")
        self.assertEqual(unknown.suffix, "")

    def test_names_match_ignoring_case_and_spaces(self):
        self._load((WHOLESALE, " оптовая "), (UNKNOWN, "Опт 2"))
        self.assertEqual(TypePrices.objects.get(uuid_1C=WHOLESALE).suffix, "wholesale_price")
        self.assertEqual(TypePrices.objects.get(uuid_1C=UNKNOWN).suffix, "wholesale_price_2")

    def test_manual_suffix_of_unknown_type_is_kept(self):
        TypePrices.objects.create(uuid_1C=UNKNOWN, type_price="Мелкий опт", suffix="wholesale_price_3")
        self._load((UNKNOWN, "Мелкий опт"))
        self.assertEqual(TypePrices.objects.get(uuid_1C=UNKNOWN).suffix, "wholesale_price_3")

    def test_renamed_type_updates_name(self):
        TypePrices.objects.create(uuid_1C=WHOLESALE, type_price="Оптовая", suffix="wholesale_price")
        self._load((WHOLESALE, "Опт3"))
        obj = TypePrices.objects.get(uuid_1C=WHOLESALE)
        self.assertEqual((obj.type_price, obj.suffix), ("Опт3", "wholesale_price_3"))


class ImportPricesTest(TestCase):
    def setUp(self):
        self.data = GetData1C()
        Category.objects.create(uuid_1C="ab1b2aba-a0c8-11ee-8400-00155d46f78d", name="Категория")
        TypePrices.objects.create(uuid_1C=RETAIL, type_price="Розничная", suffix="retail_price")
        TypePrices.objects.create(uuid_1C=WHOLESALE, type_price="Оптовая", suffix="wholesale_price")

    def _import(self, prices):
        item = {
            "ref_key": PRODUCT,
            "data_version": "AAAAAAAEW/Q=",
            "parent_key": "ab1b2aba-a0c8-11ee-8400-00155d46f78d",
            "code": "AA-00002351",
            "article": "MEC18Z",
            "description": "Плёнка для зеркал",
            "description_text": "",
            "prices": [{"price_type_key": key, "price": value} for key, value in prices],
            "in_stock": 5,
        }
        with patch.object(self.data, "get_img"), patch("vehicles.sync.apply_vehicle_data"):
            self.data.set_catalog_data_stock([item])
        return Prices.objects.get(product__uuid_1C=PRODUCT)

    def test_wholesale_price_is_imported(self):
        prices = self._import([(RETAIL, 1991), (WHOLESALE, 1500)])
        self.assertEqual(prices.retail_price, Decimal("1991"))
        self.assertEqual(prices.wholesale_price, Decimal("1500"))

    def test_wholesale_price_update_without_data_version_change(self):
        self._import([(RETAIL, 1991)])
        prices = self._import([(RETAIL, 1991), (WHOLESALE, 1500)])
        self.assertEqual(prices.wholesale_price, Decimal("1500"))

    def test_null_price_does_not_skip_product(self):
        prices = self._import([(RETAIL, 1991), (WHOLESALE, None)])
        self.assertEqual(prices.retail_price, Decimal("1991"))
        self.assertEqual(prices.wholesale_price, Decimal("0"))
        self.assertEqual(Product.objects.get(uuid_1C=PRODUCT).stock, 5)

    def test_text_price_is_parsed(self):
        prices = self._import([(RETAIL, "1 234,50"), (WHOLESALE, "abc")])
        self.assertEqual(prices.retail_price, Decimal("1234.50"))
        self.assertEqual(prices.wholesale_price, Decimal("0"))

    def test_type_without_valid_suffix_is_ignored(self):
        TypePrices.objects.create(uuid_1C=UNKNOWN, type_price="Мелкий опт", suffix="")
        TypePrices.objects.create(uuid_1C="e57af514-4c46-11ec-a9c8-f8cab8387a55", type_price="Битый", suffix="bogus")
        prices = self._import([(RETAIL, 1991), (UNKNOWN, 100)])
        self.assertEqual(prices.retail_price, Decimal("1991"))


class TypePricesAdminTest(TestCase):
    def test_admin_lists_price_types_with_field_choices(self):
        from django.contrib.auth.models import User

        TypePrices.objects.create(uuid_1C=UNKNOWN, type_price="Мелкий опт", suffix="")
        force_admin_login(self.client, User.objects.create_superuser("admin-prices", "a@example.test", "x"))
        response = self.client.get(f"/admin/catalog/typeprices/{TypePrices.objects.get().pk}/change/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="wholesale_price_2"')
        self.assertContains(response, "Не загружать")
