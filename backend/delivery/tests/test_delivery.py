import json
from decimal import Decimal
from unittest.mock import patch

import requests
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from delivery.clients import APISHIP_DOWN_CACHE_KEY
from delivery.models import DeliverySettings
from shop.models import Customer
from storefront.tests.factories import product


DELIVERY_URL = "/api/v1/delivery/"
CITY_GUID = "0e9b7384-df9b-433c-8966-9dc4db12c611"
SETTLEMENT_GUID = "b502ae45-897e-4b6f-9776-6ff49740b537"
DELIVERY_ERROR = {"detail": "Доставку сейчас не рассчитать"}


def http_response(payload, status=200):
    response = requests.Response()
    response.status_code = status
    response.encoding = "utf-8"
    response._content = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    return response


CARRIERS = [
    {"key": "cdek", "name": "СДЭК", "door": True, "point": True},
    {"key": "rupost", "name": "Почта России", "door": True, "point": True},
    {"key": "dpd", "name": "DPD", "door": True, "point": True},
]


@override_settings(
    APISHIP_BASE_URL="https://api.dev.apiship.ru/v1/",
    APISHIP_API_TOKEN="test-apiship",
    DADATA_API_TOKEN="test-dadata",
    YANDEX_MAPS_API_KEY="",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
)
class DeliveryTests(TestCase):
    client_class = APIClient

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.apiship = self.enterContext(patch("requests.request"))
        self.dadata = self.enterContext(patch("requests.post"))

    def add_item(self, item, quantity=1, client=None):
        response = (client or self.client).post(
            "/api/v1/cart/items/", {"product": item.slug, "quantity": quantity}, format="json",
        )
        self.assertEqual(response.status_code, 200)

    def calculate(self, to_point=False, **data):
        return self.client.post(
            DELIVERY_URL + "calculate/", {"city_guid": CITY_GUID, "to_point": to_point, **data}, format="json",
        )

    @override_settings(APISHIP_API_TOKEN="")
    def test_without_apiship_manual_delivery_is_available_but_quotes_are_not(self):
        response = self.client.get(DELIVERY_URL + "options/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "delivery_enabled": True,
            "carriers": CARRIERS,
            "pickup": {"enabled": True, "address": "248008, Калуга, ул. Механизаторов, 40"},
            "maps_enabled": False,
            "maps_key": None,
        })
        response = self.calculate()
        self.assertEqual((response.status_code, response.json()), (503, DELIVERY_ERROR))
        self.apiship.assert_not_called()

    @override_settings(YANDEX_MAPS_API_KEY="test-maps")
    def test_options_return_only_the_public_maps_key(self):
        DeliverySettings.objects.update_or_create(pk=1, defaults={"pickup_enabled": False})
        response = self.client.get(DELIVERY_URL + "options/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "delivery_enabled": True, "carriers": CARRIERS, "pickup": None, "maps_enabled": True, "maps_key": "test-maps",
        })

    def test_map_lookup_returns_an_address_in_the_selected_city(self):
        self.dadata.return_value = http_response({"suggestions": [
            {"value": "Другой город, 1", "data": {"city_fias_id": SETTLEMENT_GUID}},
            {"value": "Калуга, ул. Тестовая, 12", "data": {"city_fias_id": CITY_GUID}},
        ]})
        response = self.client.post(DELIVERY_URL + "geolocate/", {
            "city_guid": CITY_GUID, "lat": 54.51, "lon": 36.26,
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{"value": "Калуга, ул. Тестовая, 12"}])

    def test_apiship_http_error_timeout_and_malformed_json_return_503(self):
        self.add_item(product("Лекало бампера"))
        invalid_json = http_response({})
        invalid_json._content = b"<html>"
        self.apiship.side_effect = [http_response({}, status=500), requests.Timeout(), invalid_json]
        for error in ("HTTP 500", "таймаут", "неверный JSON"):
            with self.subTest(error=error):
                cache.delete(APISHIP_DOWN_CACHE_KEY)
                response = self.calculate()
                self.assertEqual((response.status_code, response.json()), (503, DELIVERY_ERROR))
        self.assertEqual(self.apiship.call_count, 3)

    def test_apiship_outage_is_remembered_so_buyers_do_not_wait_for_timeouts(self):
        self.add_item(product("Лекало бампера"))
        self.apiship.side_effect = requests.Timeout()
        self.assertEqual(self.calculate().status_code, 503)
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": CITY_GUID})
        self.assertEqual((response.status_code, self.apiship.call_count), (503, 1))
        # Через минуту ApiShip спрашиваем снова.
        cache.delete(APISHIP_DOWN_CACHE_KEY)
        self.apiship.side_effect = None
        self.apiship.return_value = http_response({"rows": []})
        response = self.client.get(DELIVERY_URL + "points/", {"city_guid": CITY_GUID})
        self.assertEqual((response.status_code, response.json()), (200, []))

    def test_bad_request_to_apiship_does_not_switch_it_off(self):
        self.add_item(product("Лекало бампера"))
        self.apiship.return_value = http_response({}, status=400)
        self.assertEqual(self.calculate().status_code, 503)
        self.assertIsNone(cache.get(APISHIP_DOWN_CACHE_KEY))

    def test_calc_uses_available_cart_rows_and_wholesale_price_and_sorts_tariffs(self):
        user = User.objects.create_user(username="buyer@example.com")
        Customer.objects.create(user=user, type_price="wholesale_price")
        self.client.force_login(user)
        item = product("Лекало капота", price="1200.25")
        item.prices.wholesale_price = Decimal("750.05")
        item.prices.save()
        hidden = product("Лекало бампера")
        self.add_item(item, quantity=3)
        self.add_item(product("Лекало двери", price="110.10"))
        self.add_item(hidden)
        hidden.is_archive = True
        hidden.save(update_fields=["is_archive"])
        self.apiship.return_value = http_response({
            "deliveryToDoor": [{
                "providerKey": "cdek",
                "tariffs": [
                    {"tariffId": 15, "tariffName": "Срочный", "deliveryCost": 550.1,
                     "daysMin": 1, "daysMax": 2, "feesIncluded": True, "insuranceFee": 10},
                    {"tariffId": 16, "tariffName": "Стандарт", "deliveryCost": 319.9,
                     "daysMin": 3, "feesIncluded": False, "insuranceFee": 10.11},
                    {"tariffId": 17, "tariffName": "Неверная цена", "deliveryCost": "NaN"},
                ],
            }],
            "deliveryToPoint": [{
                "providerKey": "dpd",
                "tariffs": [{"tariffId": 20, "tariffName": "До пункта", "deliveryCost": 100}],
            }],
        })

        response = self.calculate(declared_value=1, item_count=1, total=1)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            # Страховой сбор в цену не входит: включённый вычитается, отдельный не прибавляется.
            {"id": 16, "provider": "cdek", "provider_name": "СДЭК", "name": "Стандарт",
             "price": 319.9, "days_min": 3, "days_max": None, "to_point": False},
            {"id": 15, "provider": "cdek", "provider_name": "СДЭК", "name": "Срочный",
             "price": 540.1, "days_min": 1, "days_max": 2, "to_point": False},
        ])
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn("Cookie", response.headers["Vary"])
        self.assertEqual(self.apiship.call_args.args, ("post", "https://api.dev.apiship.ru/v1/calculator"))
        payload = self.apiship.call_args.kwargs
        self.assertEqual(payload["headers"]["Authorization"], "test-apiship")
        self.assertEqual(payload["timeout"], 10)
        self.assertTrue(0 < payload["json"].get("timeout", 0) < payload["timeout"] * 1000)
        self.assertEqual(payload["json"]["assessedCost"], 2360.25)
        self.assertIs(payload["json"]["includeFees"], False)
        self.assertEqual(payload["json"]["to"], {"countryCode": "RU", "cityGuid": CITY_GUID})
        self.assertEqual(payload["json"]["places"], [{"weight": 600, "length": 60, "width": 10, "height": 10}])

    def test_point_rate_uses_guest_cart_only(self):
        self.add_item(product("Лекало двери", price="150.10"), quantity=2)
        self.add_item(product("Чужое лекало", price="1000.00"), client=APIClient())
        self.apiship.return_value = http_response({
            "deliveryToPoint": [{
                "providerKey": "dpd", "providerName": "DPD Россия",
                "tariffs": [{"tariffId": 20, "tariffName": "До пункта", "deliveryCost": 370}],
            }],
        })
        response = self.calculate(to_point=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [{
            "id": 20, "provider": "dpd", "provider_name": "DPD Россия", "name": "До пункта",
            "price": 370, "days_min": None, "days_max": None, "to_point": True,
        }])
        self.assertEqual(self.apiship.call_args.kwargs["json"]["assessedCost"], 300.20)

    def test_empty_cart_does_not_call_apiship_or_start_session(self):
        response = self.calculate()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json(), {"detail": "В корзине нет товаров для заказа"})
        self.assertNotIn(settings.SESSION_COOKIE_NAME, response.cookies)
        self.apiship.assert_not_called()

    def test_calculation_requires_csrf_for_guest(self):
        client = APIClient(enforce_csrf_checks=True)
        data = {"city_guid": CITY_GUID, "to_point": True}
        response = client.post(DELIVERY_URL + "calculate/", data, format="json")
        self.assertEqual(response.status_code, 403)
        client.get("/api/v1/account/csrf/")
        response = client.post(
            DELIVERY_URL + "calculate/", data, format="json",
            HTTP_X_CSRFTOKEN=client.cookies[settings.CSRF_COOKIE_NAME].value,
        )
        self.assertEqual((response.status_code, response.json()), (400, {"detail": "В корзине нет товаров для заказа"}))
        self.apiship.assert_not_called()

    def test_short_queries_do_not_call_dadata(self):
        for endpoint in ("suggest-cities/", "suggest-address/"):
            with self.subTest(endpoint=endpoint):
                response = self.client.get(DELIVERY_URL + endpoint, {"q": " к "})
                self.assertEqual((response.status_code, response.json()), (200, []))
        self.dadata.assert_not_called()

    @override_settings(DADATA_API_TOKEN="")
    def test_without_dadata_key_delivery_is_off_and_cities_unavailable(self):
        # Без подсказок городов покупатель не выберет город: доставка выключена, остаётся самовывоз.
        self.assertFalse(self.client.get(DELIVERY_URL + "options/").json()["delivery_enabled"])
        response = self.client.get(DELIVERY_URL + "suggest-cities/", {"q": "Калуга"})
        self.assertEqual((response.status_code, response.json()), (503, DELIVERY_ERROR))
        response = self.client.get(DELIVERY_URL + "suggest-address/", {"q": "Ленина", "city_guid": CITY_GUID})
        self.assertEqual((response.status_code, response.json()), (200, []))
        self.dadata.assert_not_called()

    def test_dadata_failure_makes_cities_unavailable_but_address_stays_free_text(self):
        self.dadata.side_effect = requests.ConnectionError
        response = self.client.get(DELIVERY_URL + "suggest-cities/", {"q": "Калуга"})
        self.assertEqual((response.status_code, response.json()), (503, DELIVERY_ERROR))
        response = self.client.get(DELIVERY_URL + "suggest-address/", {"q": "Ленина", "city_guid": CITY_GUID})
        self.assertEqual((response.status_code, response.json()), (200, []))

    def test_city_suggestions_include_city_and_settlement_guids(self):
        self.dadata.return_value = http_response({"suggestions": [
            {"value": "г Калуга", "data": {"city_with_type": "г Калуга", "region_with_type": "Калужская обл",
                                           "city_fias_id": CITY_GUID}},
            {"value": "г Калуга, дер Колюпаново", "data": {"city_fias_id": CITY_GUID,
             "settlement_with_type": "дер Колюпаново", "region_with_type": "Калужская обл",
             "settlement_fias_id": SETTLEMENT_GUID}},
            {"value": "Строка без ФИАС", "data": {}},
        ]})
        response = self.client.get(DELIVERY_URL + "suggest-cities/", {"q": " Калу "})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [
            {"country": "RU", "name": "г Калуга", "region": "Калужская обл", "city_guid": CITY_GUID},
            {"country": "RU", "name": "дер Колюпаново", "region": "Калужская обл", "city_guid": SETTLEMENT_GUID},
        ])
        kwargs = self.dadata.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Token test-dadata")
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["json"]["query"], "Калу")
        self.assertEqual(kwargs["json"]["locations"], [{"country_iso_code": "RU"}])

    def test_foreign_city_suggestions_use_plain_city_names_for_apiship(self):
        self.dadata.return_value = http_response({"suggestions": [
            {"value": "Казахстан, г Алматы", "data": {
                "country_iso_code": "KZ", "city": "Алматы", "city_with_type": "г Алматы", "region": "Алматы",
                "region_with_type": "г Алматы", "city_fias_id": "relation:2465058",
                "geo_lat": "43.2182995", "geo_lon": "76.9189777",
            }},
            {"value": "Казахстан, Карагандинская обл, г Караганда", "data": {
                "country_iso_code": "KZ", "city": "Караганда", "region": "Карагандинская",
                "region_with_type": "Карагандинская обл", "city_fias_id": "relation:3577787",
            }},
            {"value": "Россия, г Алматы-подобный", "data": {"country_iso_code": "RU", "city": "Нет", "city_fias_id": CITY_GUID}},
        ]})
        response = self.client.get(DELIVERY_URL + "suggest-cities/", {"q": "Алм", "country": "KZ"})
        self.assertEqual((response.status_code, response.json()), (200, [
            {"country": "KZ", "name": "Алматы", "region": "", "city_guid": "relation:2465058",
             "lat": 43.2182995, "lon": 76.9189777},
            {"country": "KZ", "name": "Караганда", "region": "Карагандинская обл", "city_guid": "relation:3577787"},
        ]))
        self.assertEqual(self.dadata.call_args.kwargs["json"]["locations"], [{"country_iso_code": "KZ"}])
        response = self.client.get(DELIVERY_URL + "suggest-cities/", {"q": "Алм", "country": "UA"})
        self.assertEqual(response.status_code, 400)

    def test_foreign_city_is_calculated_and_listed_by_country_and_name(self):
        self.add_item(product("Лекало капота", price="1000"))
        self.apiship.return_value = http_response({"deliveryToPoint": [{
            "providerKey": "cdek", "tariffs": [{"tariffId": 1790, "tariffName": "Экспресс склад-склад", "deliveryCost": 785}],
        }]})
        minsk = {"country": "BY", "city_guid": "relation:59195", "city": " Минск "}
        response = self.calculate(to_point=True, **minsk)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()[0]["id"], 1790)
        self.assertEqual(self.apiship.call_args.kwargs["json"]["to"], {"countryCode": "BY", "city": "Минск"})

        self.apiship.return_value = http_response({"rows": [
            {"code": "MIN8", "providerKey": "cdek", "address": "Минск, ул. Кирилла Туровского, 18", "availableOperation": 3},
        ]})
        response = self.client.get(DELIVERY_URL + "points/", minsk)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([point["code"] for point in response.json()], ["MIN8"])
        self.assertEqual(self.apiship.call_args.kwargs["params"]["filter"],
                         "countryCode=BY;city=Минск;availableOperation=[2,3]")

        self.dadata.return_value = http_response({"suggestions": [{"value": "Беларусь, г Минск, ул Кирова, д 1", "data": {}}]})
        response = self.client.get(DELIVERY_URL + "suggest-address/", {**minsk, "q": "Кирова"})
        self.assertEqual(response.json(), [{"value": "Беларусь, г Минск, ул Кирова, д 1"}])
        self.assertEqual(self.dadata.call_args.kwargs["json"]["locations"], [
            {"country_iso_code": "BY", "city": "Минск"}, {"country_iso_code": "BY", "settlement": "Минск"},
        ])

    def test_foreign_city_needs_a_safe_name_and_russia_needs_a_fias_code(self):
        self.add_item(product("Лекало капота", price="1000"))
        for data in (
            {"country": "KZ", "city_guid": "relation:2465058"},
            {"country": "KZ", "city_guid": "relation:2465058", "city": "Алматы;providerKey=dpd"},
            {"country": "RU", "city_guid": "relation:2465058", "city": "Алматы"},
            {"country": "KZ", "city_guid": "Алматы", "city": "Алматы"},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.calculate(**data).status_code, 400)
                self.assertEqual(self.client.get(DELIVERY_URL + "points/", data).status_code, 400)
        self.apiship.assert_not_called()

    def test_address_suggestions_use_selected_location_and_hide_raw_data(self):
        self.dadata.return_value = http_response({"suggestions": [
            {"value": "г Калуга, ул Кирова, д 1", "data": {"postal_code": "248000"}},
            {"value": "г Калуга, ул Кирова, д 2", "data": {"postal_code": "248000", "geo_lat": "54.51", "geo_lon": "36.26"}},
        ]})
        response = self.client.get(DELIVERY_URL + "suggest-address/", {"q": "Кирова", "city_guid": CITY_GUID})
        self.assertEqual((response.status_code, response.json()), (200, [
            {"value": "г Калуга, ул Кирова, д 1"},
            {"value": "г Калуга, ул Кирова, д 2", "lat": 54.51, "lon": 36.26},
        ]))
        self.assertEqual(self.dadata.call_args.kwargs["json"]["locations"], [
            {"city_fias_id": CITY_GUID}, {"settlement_fias_id": CITY_GUID},
        ])

    def test_points_are_normalized_and_cached_per_city_for_an_hour(self):
        self.apiship.return_value = http_response({"rows": [
            {"id": "11", "code": "KLU1", "providerKey": "cdek", "address": "Калуга, Кирова 1",
             "lat": "54.51", "lng": "36.26", "timetable": "Пн–Пт 9–18", "availableOperation": 2},
            {"code": "KLU2", "providerKey": "dpd", "address": "Калуга, Кирова 2",
             "availableOperation": 3, "lat": "NaN"},
            {"code": "KLU3", "availableOperation": 1},
            {"code": "KLU4", "availableOperation": 2, "enabled": False},
        ]})
        expected = [
            {"id": 11, "code": "KLU1", "provider": "cdek", "address": "Калуга, Кирова 1",
             "lat": 54.51, "lon": 36.26, "work_time": "Пн–Пт 9–18"},
            {"id": None, "code": "KLU2", "provider": "dpd", "address": "Калуга, Кирова 2",
             "lat": None, "lon": None, "work_time": ""},
        ]
        # id пункта в ApiShip нужен только серверу (цена до пункта), покупателю не отдаём.
        shown = [{key: value for key, value in point.items() if key != "id"} for point in expected]
        url = DELIVERY_URL + "points/"
        with patch.object(cache, "set", wraps=cache.set) as cache_set:
            response = self.client.get(url, {"city_guid": CITY_GUID})
            self.assertEqual((response.status_code, response.json()), (200, shown))
            # Второй вызов set — счётчик лимита запросов; пункты кладутся в кэш один раз.
            points_sets = [c for c in cache_set.call_args_list if c.args[0] == f"delivery:points:{CITY_GUID}"]
            self.assertEqual(len(points_sets), 1)
            self.assertEqual(points_sets[0].args[1:], (expected,))
            self.assertEqual(points_sets[0].kwargs, {"timeout": 3600})
        self.assertEqual(self.client.get(url, {"city_guid": CITY_GUID}).json(), shown)
        self.apiship.assert_called_once()
        self.assertEqual(self.apiship.call_args.kwargs["params"]["filter"],
                         f"cityGuid={CITY_GUID};availableOperation=[2,3]")
        self.assertEqual(self.client.get(url, {"city_guid": SETTLEMENT_GUID}).status_code, 200)
        self.assertEqual(self.apiship.call_count, 2)

    def test_points_failure_is_not_cached(self):
        self.apiship.side_effect = [requests.Timeout(), http_response({"rows": []})]
        url = DELIVERY_URL + "points/"
        params = {"city_guid": CITY_GUID}
        first = self.client.get(url, params)
        cache.delete(APISHIP_DOWN_CACHE_KEY)  # минута после сбоя прошла
        second = self.client.get(url, params)
        self.assertEqual((first.status_code, first.json()), (503, DELIVERY_ERROR))
        self.assertEqual((second.status_code, second.json()), (200, []))

    def test_points_include_all_pages_before_caching(self):
        def point(code):
            return {"code": code, "providerKey": "cdek", "address": "Калуга", "availableOperation": 2}

        self.apiship.side_effect = [
            http_response({"rows": [point(f"KLU{i}") for i in range(1000)]}),
            http_response({"rows": [point("KLU1000")]}),
        ]
        url = DELIVERY_URL + "points/"
        params = {"city_guid": CITY_GUID}
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 1001)
        self.assertEqual(response.json()[-1]["code"], "KLU1000")
        self.assertEqual([call.kwargs["params"]["offset"] for call in self.apiship.call_args_list], [0, 1000])
        self.assertEqual(self.client.get(url, params).json(), response.json())
        self.assertEqual(self.apiship.call_count, 2)

    def test_invalid_guid_does_not_reach_upstream(self):
        guid = f"{CITY_GUID};providerKey=cdek"
        self.assertEqual(self.calculate(city_guid=guid).status_code, 400)
        self.assertEqual(self.client.get(DELIVERY_URL + "points/", {"city_guid": guid}).status_code, 400)
        self.assertEqual(self.client.get(
            DELIVERY_URL + "suggest-address/", {"q": "Кирова", "city_guid": guid},
        ).status_code, 400)
        self.apiship.assert_not_called()
        self.dadata.assert_not_called()

    def test_parcel_adds_weight_for_extra_positions(self):
        from delivery.parcel import order_parcel

        self.assertEqual(order_parcel(1), {"weight": 500, "length": 60, "width": 10, "height": 10})
        self.assertEqual(order_parcel(3), {"weight": 700, "length": 60, "width": 10, "height": 10})

    def test_find_tariff_recalculates_price_and_returns_none_when_missing(self):
        from delivery.tariffs import calculate, find_tariff

        def result(price):
            return http_response({"deliveryToPoint": [{"providerKey": "cdek", "tariffs": [
                {"tariffId": 12, "tariffName": "До пункта", "deliveryCost": price},
            ]}]})

        self.apiship.side_effect = [result("342.40"), result("355.75")]
        args = (CITY_GUID, True, 1, Decimal("200.35"))
        # Первый расчёт кэширует ответ ApiShip: find_tariff при оформлении заказа не ходит в ApiShip повторно.
        self.assertEqual(calculate(*args)[0]["price"], Decimal("342.40"))
        self.assertEqual(find_tariff(*args, tariff_id=12)["price"], Decimal("342.40"))
        self.assertIsNone(find_tariff(*args, tariff_id=99))
        self.assertEqual(self.apiship.call_count, 1)
        # После сброса кэша пересчитывает цену по свежему ответу ApiShip.
        cache.clear()
        self.assertEqual(find_tariff(*args, tariff_id=12)["price"], Decimal("355.75"))
        self.assertEqual(self.apiship.call_count, 2)

    def cdek_point_rows(self):
        # СДЭК отдаёт один тариф несколькими строками — по группам пунктов, с разной ценой и сроком.
        self.apiship.return_value = http_response({"deliveryToPoint": [{"providerKey": "cdek", "tariffs": [
            {"tariffId": 53, "tariffName": "Посылка склад-склад", "deliveryCost": 3370, "feesIncluded": True,
             "insuranceFee": 3000, "daysMin": 2, "daysMax": 3, "pointIds": [400, 401]},
            {"tariffId": 53, "tariffName": "Посылка склад-склад", "deliveryCost": 345,
             "daysMin": 1, "daysMax": 2, "pointIds": ["500"]},
            {"tariffId": 136, "tariffName": "Посылка склад-постамат", "deliveryCost": 360, "daysMin": 2, "daysMax": 2},
        ]}]})

    def test_same_tariff_in_several_rows_is_one_tariff_from_cheapest(self):
        from delivery.tariffs import calculate

        self.cdek_point_rows()
        self.assertEqual(calculate(CITY_GUID, True, 1, Decimal("3000")), [
            {"id": 53, "provider": "cdek", "provider_name": "СДЭК", "name": "Посылка склад-склад",
             "price": Decimal("345.00"), "days_min": 1, "days_max": 3, "to_point": True},
            {"id": 136, "provider": "cdek", "provider_name": "СДЭК", "name": "Посылка склад-постамат",
             "price": Decimal("360.00"), "days_min": 2, "days_max": 2, "to_point": True},
        ])

    def test_find_tariff_prices_the_chosen_point(self):
        from delivery.tariffs import find_tariff

        self.cdek_point_rows()
        args = (CITY_GUID, True, 1, Decimal("3000"), 53)
        self.assertEqual(
            [(t["price"], t["days_min"], t["days_max"]) for t in (
                find_tariff(*args, point_id=401), find_tariff(*args, point_id=500), find_tariff(*args),
                # Пункта нет ни в одной строке — справочная цена «от», как на сайте.
                find_tariff(*args, point_id=999),
            )],
            [(Decimal("370.00"), 2, 3), (Decimal("345.00"), 1, 2), (Decimal("345.00"), 1, 3), (Decimal("345.00"), 1, 3)],
        )
        self.assertEqual(find_tariff(CITY_GUID, True, 1, Decimal("3000"), 136, point_id=401)["price"], Decimal("360.00"))

    def test_conflicting_quotes_for_same_id_cannot_be_chosen(self):
        from delivery.tariffs import calculate, find_tariff

        self.apiship.return_value = http_response({
            "deliveryToDoor": [
                {"providerKey": "cdek", "tariffs": [
                    {"tariffId": 10, "tariffName": "Доставка", "deliveryCost": 100},
                    {"tariffId": 11, "tariffName": "Срочная доставка", "deliveryCost": 300},
                ]},
                {"providerKey": "dpd", "tariffs": [
                    {"tariffId": 10, "tariffName": "Доставка", "deliveryCost": 200},
                ]},
            ],
        })
        args = (CITY_GUID, False, 1, Decimal("200.35"))
        self.assertEqual([tariff["id"] for tariff in calculate(*args)], [11])
        self.assertIsNone(find_tariff(*args, tariff_id=10))
