import re
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core import mail
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from delivery.clients import DeliveryUnavailable
from delivery.models import DeliveryProvider, DeliverySettings
from onec_stub.models import StubOrder
from onec_stub.transport import route_requests_to_stub
from order.tasks import order_change
from shop.models import Customer
from shop.tasks import send_site_order_to_1c
from src.lekala_class.class_1C.ExchangeOrder1CtoMarket import OrderMarketplaceTo1C
from storefront.tests.factories import link, product


ORDERS_URL = "/api/v1/orders/"
CART_URL = "/api/v1/cart/"
CITY_GUID = "40e2e548-8ceb-4fe1-85b1-99858da122c8"
TARIFF = {
    "id": 12, "provider": "cdek", "provider_name": "СДЭК", "name": "Посылка",
    "price": Decimal("350.50"), "days_min": 2, "days_max": 4, "to_point": False,
}


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SHOP_MANAGER_EMAILS=["manager@example.ru"],
)
class SiteOrderTests(TestCase):
    client_class = APIClient

    def setUp(self):
        super().setUp()
        cache.clear()
        self.addCleanup(cache.clear)
        self.product = product("Лекало бампера", price="1200.25")
        self.payload = {
            "idempotency_key": str(uuid4()),
            "first_name": "Иван", "last_name": "Иванов",
            "email": "buyer@example.ru", "phone": "+7 (900) 123-45-67",
            "delivery": {"method": "pickup"}, "comment": "Позвоните заранее",
            "payment_method": "card", "expected_total": "2400.50",
            "receipt_consent": True, "personal_data_consent": True,
        }

    def add_item(self, item=None, *, quantity=2, client=None, **data):
        response = (client or self.client).post(
            CART_URL + "items/", {"product": (item or self.product).slug, "quantity": quantity, **data},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.content)

    def post_order(self, payload=None, *, client=None, execute_callbacks=False):
        with self.captureOnCommitCallbacks(execute=execute_callbacks):
            return (client or self.client).post(ORDERS_URL, payload or self.payload, format="json")

    def created_order(self, response):
        self.assertEqual(response.status_code, 201, response.content)
        from shop.models import SiteOrder

        return SiteOrder.objects.get(number=response.json()["number"])

    def test_guest_order_limit_does_not_limit_reading_orders(self):
        for _ in range(10):
            self.assertEqual(self.post_order().status_code, 400)
        self.assertEqual(self.post_order().status_code, 429)
        self.assertEqual(self.client.get(ORDERS_URL).status_code, 401)

    def set_invoice(self):
        self.payload.update(payment_method="invoice", inn="7707083893", organization="ООО Ромашка")
        self.payload.pop("receipt_consent")

    def set_delivery(self, method="courier"):
        self.payload["delivery"] = {
            "method": method, "city": "Тула", "city_guid": CITY_GUID, "tariff_id": 12,
            **({"point_code": "TUL1"} if method == "point" else {"address": "ул. Ленина, д. 5"}),
            "price": 1, "provider": "cdek", "point_address": "Подменённый адрес",
        }
        # Покупатель платит только за товары; доставка — примерная, при получении.
        self.payload["expected_total"] = "2400.50"

    def test_guest_order_saves_snapshot_clears_cart_and_signs_the_buyer_up(self):
        fitment = link(self.product)
        self.add_item(applicability=fitment.pk)
        self.payload.update(total=1, goods_total=1, items=[])
        response = self.post_order(execute_callbacks=True)
        order = self.created_order(response)
        self.assertRegex(order.number, r"^LP-\d{6}$")
        self.assertEqual(order.number, f"LP-{order.pk:06d}")
        self.assertEqual(response.json(), {
            "number": order.number, "payment_method": "card",
            "payment_token": str(order.payment_token), "total": 2400.50,
        })
        # Гость с новым e-mail сразу входит в созданный личный кабинет.
        self.assertEqual(order.user.email, "buyer@example.ru")
        self.assertIsNone(order.guest_cart_token)
        self.assertEqual(order.user.customer.phone, "+79001234567")
        self.assertIsNotNone(order.user.customer.personal_data_consent_at)
        self.assertEqual(self.client.get("/api/v1/account/me/").json()["email"], "buyer@example.ru")
        self.assertEqual([row["number"] for row in self.client.get(ORDERS_URL).json()], [order.number])
        self.assertIsNotNone(order.receipt_consent_at)
        self.assertEqual(order.address, "248008, Калуга, ул. Механизаторов, 40")
        item = order.items.get()
        self.assertEqual((item.product, item.applicability, item.name, item.article), (
            self.product, fitment, fitment.site_name, self.product.article_1C,
        ))
        self.product.prices.retail_price = 1
        self.product.prices.save()
        item.refresh_from_db()
        self.assertEqual((item.quantity, item.price, item.line_total), (2, Decimal("1200.25"), Decimal("2400.50")))
        self.assertEqual(self.client.get(CART_URL).json(), {"items": [], "total": 0, "count": 0})
        self.assertEqual(len(mail.outbox), 3)
        buyer, manager, welcome = mail.outbox
        self.assertEqual(welcome.to, ["buyer@example.ru"])
        password = re.search(r"Пароль: (\S+)", welcome.body).group(1)
        self.assertTrue(order.user.check_password(password))
        self.assertIn("При оформлении заказа", welcome.body)
        self.assertEqual(buyer.to, ["buyer@example.ru"])
        self.assertEqual(buyer.subject, f"Заказ {order.number} принят")
        self.assertIn(item.name, buyer.body)
        self.assertEqual(manager.to, settings.SHOP_MANAGER_EMAILS)

    def test_guest_with_foreign_mailbox_orders_without_account(self):
        # 406-ФЗ запрещает регистрацию с иностранной почтой, но не покупку: заказ остаётся гостевым.
        self.add_item()
        self.payload["email"] = "buyer@gmail.com"
        order = self.created_order(self.post_order(execute_callbacks=True))
        self.assertIsNone(order.user)
        self.assertIsNotNone(order.guest_cart_token)
        self.assertFalse(User.objects.exists())
        self.assertEqual(self.client.get("/api/v1/account/me/").status_code, 401)
        # Письма о заказе покупателю и менеджеру, приветственного письма с паролем нет.
        buyer, manager = mail.outbox
        self.assertEqual((buyer.to, buyer.subject), (["buyer@gmail.com"], f"Заказ {order.number} принят"))
        self.assertEqual(manager.to, settings.SHOP_MANAGER_EMAILS)

    def test_guest_with_registered_email_is_asked_to_log_in(self):
        from shop.models import SiteOrder

        owner = User.objects.create_user(username="buyer@example.ru", email="Buyer@Example.ru", password="secret-1")
        self.add_item()
        response = self.post_order(execute_callbacks=True)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json(), {
            "code": "email_already_registered",
            "detail": "Этот адрес электронной почты уже зарегистрирован. "
                      "Пожалуйста, войдите в личный кабинет для оформления заказа.",
        })
        self.assertFalse(SiteOrder.objects.exists())
        self.assertEqual(self.client.get(CART_URL).json()["count"], 2)
        self.assertEqual(len(mail.outbox), 0)
        # После входа тот же e-mail оформляет заказ, и он виден в профиле.
        login = self.client.post("/api/v1/account/login/", {"email": "buyer@example.ru", "password": "secret-1"}, format="json")
        self.assertEqual(login.status_code, 200, login.content)
        order = self.created_order(self.post_order())
        self.assertEqual(order.user, owner)

    def test_price_changed_returns_current_cart_without_creating_order(self):
        self.add_item()
        self.product.prices.retail_price = Decimal("1300.30")
        self.product.prices.save()
        response = self.post_order(execute_callbacks=True)
        self.assertEqual(response.status_code, 409, response.content)
        self.assertEqual(response.json(), {"code": "prices_changed", "cart": self.client.get(CART_URL).json()})
        self.assertEqual(response.json()["cart"]["total"], 2600.60)
        from shop.models import SiteOrder

        self.assertFalse(SiteOrder.objects.exists())
        self.assertEqual(mail.outbox, [])

    def test_unavailable_items_are_excluded(self):
        self.add_item()
        archived = product("Старое лекало", price=100)
        self.add_item(archived)
        archived.is_archive = True
        archived.save(update_fields=["is_archive"])
        order = self.created_order(self.post_order())
        self.assertEqual(list(order.items.values_list("product_id", flat=True)), [self.product.pk])

    def test_empty_or_unavailable_cart_cannot_be_ordered(self):
        for unavailable in (False, True):
            with self.subTest(unavailable=unavailable):
                if unavailable:
                    self.add_item()
                    self.product.is_archive = True
                    self.product.save(update_fields=["is_archive"])
                response = self.post_order()
                self.assertEqual(response.status_code, 400, response.content)
                self.assertEqual(response.json()["detail"], "В корзине нет товаров для заказа")

    def test_retry_returns_same_order_and_sends_no_second_email(self):
        self.add_item()
        first = self.post_order(execute_callbacks=True)
        self.created_order(first)
        self.add_item(quantity=1)
        retry = self.post_order(execute_callbacks=True)
        self.assertEqual(retry.status_code, 200, retry.content)
        self.assertEqual(retry.json(), first.json())
        self.assertEqual(self.client.get(CART_URL).json()["count"], 1)
        self.assertEqual(len(mail.outbox), 3)
        from shop.models import SiteOrder

        self.assertEqual(SiteOrder.objects.count(), 1)

    def test_existing_order_can_be_retried_after_pickup_is_disabled(self):
        self.add_item()
        first = self.post_order()
        self.created_order(first)
        DeliverySettings.objects.update_or_create(pk=1, defaults={"pickup_enabled": False})
        retry = self.post_order()
        self.assertEqual(retry.status_code, 200, retry.content)
        self.assertEqual(retry.json(), first.json())

    def test_retry_from_another_session_cannot_disclose_payment_token(self):
        self.add_item()
        first = self.post_order()
        self.created_order(first)
        stranger = APIClient()
        self.add_item(client=stranger)
        response = self.post_order(client=stranger)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("idempotency_key", response.json())
        self.assertNotIn(first.json()["payment_token"], response.content.decode())
        self.assertEqual(stranger.get(CART_URL).json()["count"], 2)

    def test_courier_order_uses_server_tariff_and_addresses(self):
        self.add_item()
        self.set_delivery()
        with patch("shop.orders.find_tariff", return_value=TARIFF) as find_tariff:
            order = self.created_order(self.post_order())
        find_tariff.assert_called_once_with({"countryCode": "RU", "cityGuid": CITY_GUID}, False, 1, Decimal("2400.50"), 12, wholesale=False, point_id=None)
        self.assertEqual((order.goods_total, order.delivery_price, order.total), (
            Decimal("2400.50"), Decimal("350.50"), Decimal("2400.50"),
        ))
        self.assertEqual((order.provider, order.tariff_name, order.address), ("cdek", "Посылка", "ул. Ленина, д. 5"))

    def test_kazakh_order_is_priced_by_city_name_and_shows_the_country(self):
        self.add_item()
        self.set_delivery()
        self.payload["phone"] = "+7 (701) 123-45-67"
        self.payload["delivery"].update(country="KZ", city="Алматы", city_guid="relation:2465058")
        with patch("shop.orders.find_tariff", return_value=TARIFF) as find_tariff:
            order = self.created_order(self.post_order(execute_callbacks=True))
        find_tariff.assert_called_once_with(
            {"countryCode": "KZ", "city": "Алматы"}, False, 1, Decimal("2400.50"), 12, wholesale=False, point_id=None,
        )
        self.assertEqual((order.country, order.city, order.city_guid, order.phone),
                         ("KZ", "Алматы", "relation:2465058", "+77011234567"))
        self.assertEqual(order.city_label, "Казахстан, Алматы")
        self.assertIn("Казахстан, Алматы, ул. Ленина, д. 5", OrderMarketplaceTo1C(order).prepare_order_data()["Комментарий"])
        self.assertIn("Казахстан, Алматы", mail.outbox[1].body)

    def test_foreign_order_needs_a_city_name_without_filter_syntax(self):
        self.add_item()
        self.set_delivery()
        self.payload["delivery"].update(country="BY", city="Минск;x=1", city_guid="relation:59195")
        response = self.post_order()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("city", response.json()["delivery"])

    def test_changed_delivery_estimate_does_not_block_the_order(self):
        # Стоимость доставки примерная и оплачивается при получении: сверяется только сумма товаров.
        self.add_item()
        self.set_delivery()
        with patch("shop.orders.find_tariff", return_value={**TARIFF, "price": Decimal("999.00")}):
            order = self.created_order(self.post_order())
        self.assertEqual((order.delivery_price, order.total), (Decimal("999.00"), Decimal("2400.50")))

    def test_point_order_uses_point_from_selected_city_and_provider(self):
        self.add_item()
        self.set_delivery("point")
        points = [
            {"code": "TUL1", "provider": "dpd", "address": "Неверный перевозчик"},
            {"id": 7, "code": "TUL1", "provider": "cdek", "address": "Тула, ул. Ленина, д. 10"},
        ]
        cache.set(f"delivery:points:{CITY_GUID}", points)
        with patch("shop.orders.find_tariff", return_value={**TARIFF, "to_point": True}) as find_tariff:
            order = self.created_order(self.post_order())
            self.payload["idempotency_key"] = str(uuid4())
            self.payload["delivery"]["point_code"] = "INVALID"
            self.add_item()
            invalid = self.post_order()
        # Цена — до выбранного пункта (id пункта в ApiShip); неверный пункт отклоняется до расчёта.
        find_tariff.assert_called_once_with({"countryCode": "RU", "cityGuid": CITY_GUID}, True, 1, Decimal("2400.50"), 12, wholesale=False, point_id=7)
        self.assertEqual((order.point_code, order.point_address, order.delivery_price), (
            "TUL1", points[1]["address"], Decimal("350.50"),
        ))
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("point_code", invalid.json()["delivery"])

    def test_missing_or_unavailable_tariff_saves_order_without_delivery_price(self):
        # Доставка оплачивается при получении: без расчёта заказ не теряем, цену уточнит менеджер.
        for result in ({"return_value": None}, {"side_effect": DeliveryUnavailable}):
            with self.subTest(**result):
                self.add_item()
                self.set_delivery()
                self.payload["idempotency_key"] = str(uuid4())
                with patch("shop.orders.find_tariff", **result):
                    order = self.created_order(self.post_order())
                self.assertEqual((order.provider, order.tariff_id, order.delivery_price), ("cdek", None, None))

    def test_order_keeps_the_chosen_carrier(self):
        self.add_item()
        self.set_delivery()
        self.payload["delivery"]["provider"] = "dpd"
        with patch("shop.orders.find_tariff", return_value={**TARIFF, "provider": "dpd", "name": "DPD Classic"}):
            order = self.created_order(self.post_order(execute_callbacks=True))
        self.assertEqual((order.provider, order.tariff_name), ("dpd", "DPD Classic"))
        self.assertIn("Доставка: DPD, ≈ 350,50 ₽", mail.outbox[0].body)

    def test_tariff_of_another_carrier_is_not_saved(self):
        self.add_item()
        self.set_delivery()
        self.payload["delivery"]["provider"] = "dpd"
        with patch("shop.orders.find_tariff", return_value=TARIFF):
            order = self.created_order(self.post_order())
        self.assertEqual((order.provider, order.delivery_price), ("dpd", None))

    def test_carrier_switched_off_in_admin_is_rejected(self):
        DeliveryProvider.objects.filter(provider_key="dpd").update(is_active=False)
        self.add_item()
        self.set_delivery()
        self.payload["delivery"]["provider"] = "dpd"
        response = self.post_order()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("provider", response.json()["delivery"])

    def test_cdek_order_can_save_a_manual_pickup_address_without_a_quote(self):
        self.add_item()
        self.payload["delivery"] = {
            "method": "point", "city": "Тула", "city_guid": CITY_GUID,
            "point_address": "Тула, ул. Ленина, д. 10",
        }
        with patch("shop.orders.find_tariff") as quote, patch("shop.orders._get_points") as points:
            order = self.created_order(self.post_order(execute_callbacks=True))
        quote.assert_not_called()
        points.assert_not_called()
        self.assertEqual((order.provider, order.point_code, order.point_address), (
            "cdek", "", "Тула, ул. Ленина, д. 10",
        ))
        self.assertIsNone(order.delivery_price)
        self.assertEqual(order.total, Decimal("2400.50"))
        self.assertIn("Доставка: СДЭК, стоимость уточнит менеджер", mail.outbox[0].body)

    def test_unquoted_pickup_code_must_belong_to_cdek(self):
        self.add_item()
        self.payload["delivery"] = {"method": "point", "city": "Тула", "city_guid": CITY_GUID, "point_code": "TUL1"}
        cache.set(f"delivery:points:{CITY_GUID}", [{"code": "TUL1", "provider": "dpd", "address": "Тула, 1"}])
        response = self.post_order()
        self.assertEqual(response.status_code, 400)
        self.assertIn("point_code", response.json()["delivery"])

    def test_delivery_unavailable_preserves_cart(self):
        # Пункт выдачи без списка служб не проверить: заказ не создаём, корзина остаётся.
        self.add_item()
        self.set_delivery("point")
        with patch("shop.orders.find_tariff", return_value=None), \
                patch("shop.orders._get_points", side_effect=DeliveryUnavailable):
            response = self.post_order()
        self.assertEqual(response.status_code, 503, response.content)
        self.assertEqual(self.client.get(CART_URL).json()["count"], 2)

    def test_disabled_pickup_is_rejected(self):
        DeliverySettings.objects.update_or_create(pk=1, defaults={"pickup_enabled": False})
        self.add_item()
        response = self.post_order()
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("method", response.json()["delivery"])

    def test_required_checkout_fields(self):
        self.add_item()
        cases = [
            ({"receipt_consent": False}, {"receipt_consent"}),
            ({"payment_method": "invoice"}, {"inn", "organization"}),
            ({"payment_method": "invoice", "inn": "7707083894", "organization": "ООО Ромашка"}, {"inn"}),
            ({"personal_data_consent": False}, {"personal_data_consent"}),
            ({"delivery": {"method": "courier"}}, {"delivery"}),
        ]
        for data, fields in cases:
            with self.subTest(data=data):
                response = self.post_order({**self.payload, **data})
                self.assertEqual(response.status_code, 400, response.content)
                self.assertTrue(fields <= response.json().keys())
        for field in ("personal_data_consent", "receipt_consent"):
            with self.subTest(missing=field):
                response = self.post_order({key: value for key, value in self.payload.items() if key != field})
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn(field, response.json())

    def test_invoice_uses_customer_price_and_fills_only_missing_profile_fields(self):
        user = User.objects.create_user(username="customer@example.ru")
        customer = Customer.objects.create(user=user, type_price="wholesale_price", organization="ООО Профиль")
        self.product.prices.wholesale_price = Decimal("800.75")
        self.product.prices.save()
        self.client.force_login(user)
        self.set_invoice()
        self.payload["expected_total"] = "1601.50"
        self.add_item()
        order = self.created_order(self.post_order())
        customer.refresh_from_db()
        self.assertEqual((customer.inn, customer.organization), ("7707083893", "ООО Профиль"))
        self.assertEqual((order.user, order.inn, order.organization, order.total), (
            user, "7707083893", "ООО Ромашка", Decimal("1601.50"),
        ))
        self.assertIsNone(order.receipt_consent_at)

    def test_order_fills_empty_account_fields_but_keeps_filled_ones(self):
        user = User.objects.create_user(username="admin@example.ru", is_staff=True)
        self.client.force_login(user)
        self.add_item()
        self.created_order(self.post_order())
        user.refresh_from_db()
        self.assertEqual((user.first_name, user.last_name, user.customer.phone), ("Иван", "Иванов", "+79001234567"))
        self.assertTrue(self.client.get("/api/v1/account/me/").json()["phone"])

        self.add_item()
        self.created_order(self.post_order({
            **self.payload, "idempotency_key": str(uuid4()), "first_name": "Пётр", "phone": "+7 (900) 765-43-21",
        }))
        user.refresh_from_db()
        self.assertEqual((user.first_name, user.customer.phone), ("Иван", "+79001234567"))

    def test_personal_data_consent_is_asked_once_per_policy_revision(self):
        from django.utils import timezone

        from shop.accounts import current_policy_revision

        user = User.objects.create_user(username="customer@example.ru")
        customer = Customer.objects.create(user=user)
        self.client.force_login(user)
        payload = {key: value for key, value in self.payload.items() if key != "personal_data_consent"}
        self.add_item()
        # Согласия в профиле нет — без галочки заказ не оформляется.
        response = self.post_order(payload)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("personal_data_consent", response.json())
        self.assertFalse(self.client.get("/api/v1/account/me/").json()["personal_data_consent"])

        first = self.created_order(self.post_order())
        customer.refresh_from_db()
        self.assertEqual(customer.personal_data_consent_at, first.personal_data_consent_at)
        self.assertEqual(customer.policy_revision, current_policy_revision())
        self.assertTrue(self.client.get("/api/v1/account/me/").json()["personal_data_consent"])

        # Дальше — без галочки, в заказе дата согласия из профиля.
        self.add_item()
        second = self.created_order(self.post_order({**payload, "idempotency_key": str(uuid4())}))
        self.assertEqual(second.personal_data_consent_at, customer.personal_data_consent_at)

        # Новая редакция политики — спрашиваем снова.
        Customer.objects.filter(pk=customer.pk).update(policy_revision=timezone.now().isoformat())
        self.add_item()
        response = self.post_order({**payload, "idempotency_key": str(uuid4())})
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("personal_data_consent", response.json())

    def test_guest_always_confirms_personal_data_consent(self):
        self.add_item()
        payload = {key: value for key, value in self.payload.items() if key != "personal_data_consent"}
        response = self.post_order(payload)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("personal_data_consent", response.json())

    def test_every_new_order_schedules_immediate_exchange_once(self):
        for set_payment in (lambda: None, self.set_invoice):
            self.add_item()
            set_payment()
            self.payload["idempotency_key"] = str(uuid4())
            with self.subTest(self.payload["payment_method"]), \
                    patch("shop.orders.send_site_order_to_1c.apply_async") as enqueue:
                order = self.created_order(self.post_order(execute_callbacks=True))
                self.assertEqual(self.post_order(execute_callbacks=True).status_code, 200)
                enqueue.assert_called_once_with(args=[order.pk], retry=False)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.smtp.EmailBackend")
    def test_smtp_order_emails_are_dispatched_off_request_path(self):
        from kombu.exceptions import OperationalError
        from shop.tasks import send_order_created_emails_task

        self.add_item()
        with patch("shop.orders.send_site_order_to_1c.apply_async"), \
                patch("shop.orders.send_order_created_emails_task.apply_async") as enqueue_emails, \
                patch("shop.orders.threading.Thread") as thread_cls:
            order = self.created_order(self.post_order(execute_callbacks=True))
            enqueue_emails.assert_called_once_with(args=[order.pk], retry=False)
            thread_cls.assert_called_once()
            thread_cls.return_value.start.assert_called_once()

        # При недоступном брокере Celery письма о заказе отправляются синхронным фолбэком.
        self.add_item()
        self.payload["idempotency_key"] = str(uuid4())
        with patch("shop.orders.send_site_order_to_1c.apply_async"), \
                patch("shop.orders.send_order_created_emails_task.apply_async", side_effect=OperationalError("down")), \
                patch("shop.orders.send_order_created_emails") as sync_send:
            fallback_order = self.created_order(self.post_order(execute_callbacks=True))
            sync_send.assert_called_once_with(fallback_order)

        # Сама Celery-задача отправляет письма по order_id и возвращает False для несуществующего заказа.
        with patch("shop.tasks.send_order_created_emails") as task_send:
            self.assertTrue(send_order_created_emails_task(order.pk))
            task_send.assert_called_once_with(order)
            self.assertFalse(send_order_created_emails_task(9999999))

    def test_order_list_and_detail_are_private_and_use_saved_items(self):
        self.add_item()
        guest_order = self.created_order(self.post_order())
        user = User.objects.create_user(username="customer@example.ru")
        self.client.force_login(user)
        self.payload["idempotency_key"] = str(uuid4())
        self.add_item()
        order = self.created_order(self.post_order())
        detail_url = f"{ORDERS_URL}{order.number}/"
        listing = self.client.get(ORDERS_URL)
        self.assertEqual([row["number"] for row in listing.json()], [order.number])
        detail = self.client.get(detail_url)
        self.assertEqual(detail.json()["items"][0]["price"], 1200.25)
        self.assertEqual(detail.json()["status"], "new")
        self.assertEqual(detail.json()["delivery"]["method"], "pickup")
        self.assertIn("no-store", detail.headers["Cache-Control"])
        self.assertEqual(self.client.get(f"{ORDERS_URL}{guest_order.number}/").status_code, 404)
        other = APIClient()
        self.assertEqual(other.get(detail_url).status_code, 401)
        other.force_login(User.objects.create_user(username="other@example.ru"))
        self.assertEqual(other.get(detail_url).status_code, 404)

    def test_guest_order_creation_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        response = self.post_order(client=client)
        self.assertEqual(response.status_code, 403, response.content)

    def test_prepare_order_data_uses_goods_total_and_full_comment(self):
        self.add_item()
        self.set_invoice()
        self.set_delivery()
        with patch("shop.orders.find_tariff", return_value=TARIFF):
            order = self.created_order(self.post_order())
        data = OrderMarketplaceTo1C(order).prepare_order_data()
        self.assertEqual(data["Покупатель"], "Сайт: ООО Ромашка")
        self.assertEqual(data["Номер"], order.number)
        self.assertEqual(data["СуммаДокумента"], 2400.50)
        self.assertEqual(data["Товары"], [{
            "Номенклатура_Key": str(self.product.uuid_1C), "Количество": 2, "Цена": 1200.25,
        }])
        for text in (
            "+79001234567", "buyer@example.ru", "7707083893", "Счёт", "Посылка",
            "Тула", "ул. Ленина, д. 5", "≈ 350.50 ₽ при получении", "Позвоните заранее",
        ):
            self.assertIn(text, data["Комментарий"])

    @override_settings(ONEC_STUB_ENABLED=True)
    def test_order_change_sends_every_order_once_without_waiting_for_payment(self):
        self.add_item()
        card = self.created_order(self.post_order())
        self.add_item()
        self.set_invoice()
        self.payload["idempotency_key"] = str(uuid4())
        invoice = self.created_order(self.post_order())
        self.add_item()
        self.payload["idempotency_key"] = str(uuid4())
        canceled = self.created_order(self.post_order())
        canceled.status = "canceled"
        canceled.save(update_fields=["status"])
        with route_requests_to_stub():
            order_change()
            # Оплата после передачи не создаёт в 1С второй заказ.
            card.status = "paid"
            card.save(update_fields=["status"])
            order_change()
        canceled.refresh_from_db()
        self.assertFalse(canceled.exchange_1c)
        invoice.refresh_from_db()
        card.refresh_from_db()
        self.assertTrue(invoice.exchange_1c)
        self.assertTrue(card.exchange_1c)
        self.assertEqual(StubOrder.objects.count(), 2)
        data = StubOrder.objects.get(number=card.number).body
        self.assertEqual(data["Покупатель"], "Сайт: Иванов Иван")
        self.assertIn("Карта онлайн, не оплачен на момент передачи", data["Комментарий"])
        self.assertIn("Карта онлайн, оплачен", OrderMarketplaceTo1C(card).prepare_order_data()["Комментарий"])

    def test_order_can_be_paid_while_it_is_being_sent_to_1c(self):
        self.add_item()
        order = self.created_order(self.post_order())
        queries = []

        def send(exchange):
            # Вторая задача в это время тот же заказ не берёт.
            self.assertFalse(send_site_order_to_1c(order.pk))
            queries.extend(query["sql"] for query in captured.captured_queries)
            return True

        with patch.object(OrderMarketplaceTo1C, "send_to_1c", autospec=True, side_effect=send) as sending, \
                CaptureQueriesContext(connection) as captured:
            self.assertTrue(send_site_order_to_1c(order.pk))
            self.assertEqual(sending.call_count, 1)
        # Блокировка строки на время ответа 1С (до минуты) задержала бы подтверждение оплаты.
        self.assertTrue(queries)
        self.assertFalse([sql for sql in queries if "FOR UPDATE" in sql])

    def test_schema_describes_order_creation_and_history(self):
        schema = SchemaGenerator().get_schema(public=True)
        paths = schema["paths"]
        responses = paths[ORDERS_URL]["post"]["responses"]
        self.assertTrue({"200", "201", "400", "409", "503"} <= responses.keys())
        for path in (ORDERS_URL, ORDERS_URL + "{number}/"):
            self.assertEqual(paths[path]["get"]["security"], [{"cookieAuth": []}])
        components = schema["components"]["schemas"]
        payment_request = components["CreateSiteOrder"]["properties"]["payment_method"]["$ref"]
        payment_response = components["SiteOrderCreated"]["properties"]["payment_method"]["allOf"][0]["$ref"]
        self.assertEqual(payment_request, payment_response)
