from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from delivery.tests.test_delivery import CITY_GUID, DELIVERY_URL, http_response


CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(APISHIP_API_TOKEN="test-apiship", DADATA_API_TOKEN="test-dadata", CACHES=CACHES)
class DeliveryLimitTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.apiship = self.enterContext(patch("requests.request", return_value=http_response({"rows": []})))
        self.dadata = self.enterContext(patch("requests.post", return_value=http_response({"suggestions": []})))

    def test_city_guid_must_be_a_uuid(self):
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": "random-cache-key"})
        self.assertEqual(response.status_code, 400)
        self.apiship.assert_not_called()

    def test_suggestions_and_points_are_limited_per_ip(self):
        for url, params in (
            ("suggest-cities/", {"q": "Калуга"}),
            ("points/", {"city_guid": CITY_GUID}),
        ):
            with self.subTest(url=url):
                cache.clear()
                for _ in range(60):
                    self.assertEqual(self.client.get(DELIVERY_URL + url, params, REMOTE_ADDR="192.0.2.5").status_code, 200)
                self.assertEqual(self.client.get(DELIVERY_URL + url, params, REMOTE_ADDR="192.0.2.5").status_code, 429)
                self.assertEqual(self.client.get(DELIVERY_URL + url, params, REMOTE_ADDR="192.0.2.6").status_code, 200)


@override_settings(CACHES=CACHES, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class RegisterLimitTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_registration_is_limited_per_ip(self):
        def register(n, ip="192.0.2.7"):
            return self.client.post("/api/v1/account/register/", {
                "email": f"buyer{n}@example.com", "password": "Ve7y-strong-pass", "first_name": "Иван", "last_name": "Иванов",
                "phone": "+79001234567", "personal_data_consent": True,
            }, format="json", REMOTE_ADDR=ip)

        for n in range(10):
            response = register(n)
            self.assertEqual(response.status_code, 201, response.content)
            self.client.logout()
        self.assertEqual(register(10).status_code, 429)
        self.assertEqual(register(11, ip="192.0.2.8").status_code, 201)
