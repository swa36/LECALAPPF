from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from delivery.models import DeliveryProvider, DeliverySettings
from delivery.tests.test_delivery import CITY_GUID, DELIVERY_URL, http_response
from lekala_ppf.testing import force_admin_login
from shop.models import Customer
from storefront.tests.factories import product


def quote(*providers, group="deliveryToDoor"):
    return http_response({group: [
        {"providerKey": key, "tariffs": [{"tariffId": tariff_id, "tariffName": f"Тариф {tariff_id}", "deliveryCost": price}]}
        for key, tariff_id, price in providers
    ]})


@override_settings(
    APISHIP_BASE_URL="https://api.dev.apiship.ru/v1/",
    APISHIP_API_TOKEN="test-apiship",
    YANDEX_MAPS_API_KEY="",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class DeliveryProviderTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.apiship = self.enterContext(patch("requests.request"))
        response = self.client.post("/api/v1/cart/items/", {"product": product("Лекало").slug}, format="json")
        self.assertEqual(response.status_code, 200)

    def calculate(self, to_point=False):
        return self.client.post(DELIVERY_URL + "calculate/", {"city_guid": CITY_GUID, "to_point": to_point}, format="json")

    def test_initial_providers_are_cdek_rupost_dpd_with_dellin_switched_off(self):
        self.assertEqual(
            list(DeliveryProvider.objects.values_list("provider_key", "is_active")),
            [("cdek", True), ("rupost", True), ("dpd", True), ("dellin", False)],
        )

    def test_only_active_providers_for_the_mode_are_requested_and_shown(self):
        DeliveryProvider.objects.filter(provider_key="dpd").update(is_active=False)
        DeliveryProvider.objects.filter(provider_key="rupost").update(for_door=False)
        self.apiship.return_value = quote(("cdek", 1, 300), ("dpd", 2, 200), ("rupost", 3, 100), ("boxberry", 4, 50))

        response = self.calculate()

        self.assertEqual(response.status_code, 200)
        self.assertEqual([tariff["provider"] for tariff in response.json()], ["cdek"])
        self.assertEqual(self.apiship.call_args.kwargs["json"]["providerKeys"], ["cdek"])

    def test_excluded_tariffs_are_hidden(self):
        DeliveryProvider.objects.filter(provider_key="cdek").update(excluded_tariff_ids=[1])
        self.apiship.return_value = http_response({"deliveryToPoint": [{"providerKey": "cdek", "tariffs": [
            {"tariffId": 1, "tariffName": "Скрытый", "deliveryCost": 100},
            {"tariffId": 5, "tariffName": "Видимый", "deliveryCost": 200},
        ]}]})
        response = self.calculate(to_point=True)
        self.assertEqual([tariff["id"] for tariff in response.json()], [5])

    def test_retail_and_wholesale_buyers_see_their_providers(self):
        DeliveryProvider.objects.filter(provider_key="dpd").update(for_retail=False)
        DeliveryProvider.objects.filter(provider_key="cdek").update(for_wholesale=False)
        self.apiship.return_value = quote(("cdek", 1, 300), ("dpd", 2, 200))
        self.assertEqual([tariff["provider"] for tariff in self.calculate().json()], ["cdek"])

        user = User.objects.create_user(username="opt@example.com")
        Customer.objects.create(user=user, type_price="wholesale_price")
        self.client.force_login(user)
        self.client.post("/api/v1/cart/items/", {"product": product("Лекало опт").slug}, format="json")
        self.assertEqual([tariff["provider"] for tariff in self.calculate().json()], ["dpd"])

    def test_no_active_providers_means_no_tariffs_and_no_apiship_call(self):
        DeliveryProvider.objects.update(is_active=False)
        response = self.calculate()
        self.assertEqual((response.status_code, response.json()), (200, []))
        self.apiship.assert_not_called()

    def test_find_tariff_ignores_switched_off_provider(self):
        from delivery.tariffs import find_tariff

        DeliveryProvider.objects.filter(provider_key="cdek").update(is_active=False)
        self.apiship.return_value = quote(("cdek", 1, 300))
        self.assertIsNone(find_tariff(CITY_GUID, False, 1, Decimal("100"), 1))

    def test_points_show_only_active_point_providers_and_cache_the_full_list(self):
        DeliveryProvider.objects.filter(provider_key="dpd").update(for_pvz=False)
        self.apiship.return_value = http_response({"rows": [
            {"code": "A", "providerKey": "cdek", "address": "Калуга, 1", "availableOperation": 2},
            {"code": "B", "providerKey": "dpd", "address": "Калуга, 2", "availableOperation": 2},
        ]})
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": CITY_GUID})
        self.assertEqual([point["code"] for point in response.json()], ["A"])
        self.assertEqual(len(cache.get(f"delivery:points:{CITY_GUID}")), 2)

    def test_options_list_carriers_for_the_buyer_price_type(self):
        DeliveryProvider.objects.filter(provider_key="rupost").update(for_retail=False)
        DeliveryProvider.objects.filter(provider_key="dpd").update(for_door=False)
        carriers = self.client.get(DELIVERY_URL + "options/").json()["carriers"]
        self.assertEqual(carriers, [
            {"key": "cdek", "name": "СДЭК", "door": True, "point": True},
            {"key": "dpd", "name": "DPD", "door": False, "point": True},
        ])
        DeliveryProvider.objects.update(is_active=False)
        options = self.client.get(DELIVERY_URL + "options/").json()
        self.assertEqual((options["carriers"], options["delivery_enabled"]), ([], False))

    def test_points_of_a_switched_off_carrier_are_not_returned(self):
        DeliveryProvider.objects.filter(provider_key="dpd").update(is_active=False)
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": CITY_GUID, "provider": "dpd"})
        self.assertEqual((response.status_code, response.json()), (200, []))
        self.apiship.assert_not_called()

    def test_points_can_be_limited_to_one_carrier(self):
        self.apiship.return_value = http_response({"rows": [
            {"code": "A", "providerKey": "cdek", "address": "Калуга, 1", "availableOperation": 2},
            {"code": "B", "providerKey": "dpd", "address": "Калуга, 2", "availableOperation": 2},
        ]})
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": CITY_GUID, "provider": "cdek"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([point["code"] for point in response.json()], ["A"])


@override_settings(APISHIP_API_TOKEN="test-apiship", YANDEX_MAPS_API_KEY="")
class DeliverySettingsTests(TestCase):
    client_class = APIClient

    def test_defaults_are_the_kaluga_warehouse_and_pickup(self):
        settings = DeliverySettings.load()
        self.assertEqual(settings.pk, 1)
        self.assertEqual(settings.sender(), {
            "countryCode": "RU", "city": "Калуга", "cityGuid": "b502ae45-897e-4b6f-9776-6ff49740b537",
            "address": "ул. Механизаторов, 40", "index": "248008",
        })
        self.assertTrue(settings.pickup_enabled)
        self.assertEqual(settings.pickup_address, "248008, Калуга, ул. Механизаторов, 40")

    def test_options_take_pickup_from_admin_settings(self):
        DeliverySettings.objects.update_or_create(pk=1, defaults={"pickup_enabled": True, "pickup_address": "Склад, 1"})
        response = self.client.get(DELIVERY_URL + "options/")
        self.assertEqual(response.json()["pickup"], {"enabled": True, "address": "Склад, 1"})
        DeliverySettings.objects.filter(pk=1).update(pickup_enabled=False)
        self.assertIsNone(self.client.get(DELIVERY_URL + "options/").json()["pickup"])

    def test_parcel_uses_admin_settings(self):
        from delivery.parcel import order_parcel

        DeliverySettings.objects.update_or_create(pk=1, defaults={
            "parcel_weight": 450, "parcel_length": 84, "parcel_width": 14, "parcel_height": 12, "parcel_extra_weight": 75,
        })
        self.assertEqual(order_parcel(3), {"weight": 600, "length": 84, "width": 14, "height": 12})

    def test_admin_lists_providers_and_edits_the_single_settings_row(self):
        admin = User.objects.create_superuser("admin", "admin@example.com", "pass")
        force_admin_login(self.client, admin)
        self.assertEqual(self.client.get("/admin/delivery/deliveryprovider/").status_code, 200)
        self.assertEqual(self.client.get("/admin/delivery/deliveryprovider/add/").status_code, 200)
        DeliverySettings.load()
        self.assertEqual(self.client.get("/admin/delivery/deliverysettings/1/change/").status_code, 200)
        self.assertEqual(self.client.get("/admin/delivery/deliverysettings/add/").status_code, 403)


@override_settings(
    APISHIP_API_TOKEN="test-apiship",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class DeliveryProviderAdminTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.apiship = self.enterContext(patch("requests.request"))
        self.apiship.side_effect = lambda method, url, **kwargs: http_response(
            {"rows": [{"providerKey": "cdek"}, {"providerKey": "boxberry"}, {"providerKey": "pecom", "archive": 1}]}
            if url.endswith("/connections") else
            {"rows": [{"key": "cdek", "name": "СДЭК"}, {"key": "boxberry", "name": "Boxberry"}, {"key": "pecom", "name": "ПЭК"}]}
        )
        force_admin_login(self.client, User.objects.create_superuser("admin", "admin@example.com", "pass"))

    def form(self, instance=None, data=None):
        from delivery.admin import DeliveryProviderForm

        return DeliveryProviderForm(data=data, instance=instance)

    def test_new_carrier_can_be_chosen_only_from_apiship_connections(self):
        # cdek уже добавлен, pecom в архиве ApiShip.
        self.assertEqual([key for key, _ in self.form().fields["provider_key"].choices], ["", "boxberry"])
        invalid = self.form(data={"provider_key": "pickpoint", "display_order": 0})
        self.assertFalse(invalid.is_valid())
        self.assertIn("provider_key", invalid.errors)

    def test_name_defaults_to_the_apiship_name(self):
        form = self.form(data={
            "provider_key": "boxberry", "name": "", "is_active": "on", "for_door": "on", "for_pvz": "on",
            "for_retail": "on", "for_wholesale": "on", "excluded_tariff_ids": "[]", "display_order": 5,
        })
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().name, "Boxberry")

    def test_existing_carrier_stays_editable_when_disconnected_or_apiship_is_down(self):
        dpd = DeliveryProvider.objects.get(provider_key="dpd")
        self.assertIn("dpd", [key for key, _ in self.form(instance=dpd).fields["provider_key"].choices])
        cache.clear()
        self.apiship.side_effect = None
        self.apiship.return_value = http_response({}, status=500)
        self.assertEqual([key for key, _ in self.form(instance=dpd).fields["provider_key"].choices], ["", "dpd"])

    def test_admin_pages_open(self):
        for url in ("/admin/delivery/deliveryprovider/", "/admin/delivery/deliveryprovider/add/"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)
