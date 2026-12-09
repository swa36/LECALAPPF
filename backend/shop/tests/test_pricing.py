from decimal import Decimal

from django.contrib.auth.models import AnonymousUser, User
from django.test import SimpleTestCase, TestCase
from django.utils.cache import has_vary_header
from rest_framework.test import APIClient

from catalog.models import Prices
from shop.models import Customer
from shop.pricing import price_field, unit_price
from storefront.paths import link_path
from storefront.tests.factories import link, product


class PricingTests(SimpleTestCase):
    def test_price_field_anonymous_is_retail(self):
        self.assertEqual(price_field(AnonymousUser()), "retail_price")

    def test_unit_price_falls_back_to_retail_when_zero(self):
        prices = Prices(retail_price=Decimal("1250.50"), wholesale_price=Decimal("0.00"))
        self.assertEqual(unit_price(prices, "wholesale_price"), Decimal("1250.50"))


class StorefrontPriceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="buyer@example.com")
        cls.film = product("Плёнка", price=1000)
        Prices.objects.filter(product=cls.film).update(wholesale_price=Decimal("650.50"))
        cls.fitment = link(cls.film)

    def set_wholesale_price_type(self):
        Customer.objects.create(user=self.user, type_price="wholesale_price")

    def test_price_field_uses_customer_type(self):
        self.assertEqual(price_field(self.user), "retail_price")
        self.set_wholesale_price_type()
        self.assertEqual(price_field(self.user), "wholesale_price")

    def product_endpoints(self):
        return (
            ("/api/v1/products/", True),
            (f"/api/v1/products/{self.film.slug}/", False),
            ("/api/v1/products/?make=aito", True),
            (f"/api/v1{link_path(self.fitment)}", False),
            ("/api/v1/search/?q=Плёнка", True),
        )

    def test_product_card_price_follows_logged_in_customer_type(self):
        self.set_wholesale_price_type()
        buyer = APIClient()
        buyer.force_login(self.user)

        for client, price in ((APIClient(), 1000), (buyer, 650.50)):
            for url, is_list in self.product_endpoints():
                with self.subTest(url=url, price=price):
                    response = client.get(url)
                    self.assertEqual(response.status_code, 200)
                    data = response.json()
                    cards = data["results"] if is_list else [data]
                    self.assertTrue(cards)
                    self.assertEqual([card["price"] for card in cards], [price] * len(cards))

    def test_storefront_responses_vary_on_cookie(self):
        for url, _ in self.product_endpoints():
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(has_vary_header(response, "Cookie"))

    def test_price_sorting_uses_customer_price_with_retail_fallback(self):
        self.set_wholesale_price_type()
        regular = product("Другая плёнка", price=800)
        link(regular)
        self.client.force_login(self.user)

        for filters in ({}, {"make": "aito"}):
            for ordering, expected in (
                ("price", [650.50, 800]),
                ("-price", [800, 650.50]),
            ):
                with self.subTest(filters=filters, ordering=ordering):
                    response = self.client.get("/api/v1/products/", {**filters, "ordering": ordering})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual([card["price"] for card in response.json()["results"]], expected)
