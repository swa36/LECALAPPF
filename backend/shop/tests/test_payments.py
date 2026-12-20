import base64
import hmac
import json
from decimal import Decimal
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.utils import timezone
from drf_spectacular.generators import SchemaGenerator

from lekala_ppf.testing import force_admin_login
from shop.emails import send_order_created_emails
from shop.models import SiteOrder
from storefront.tests.factories import product


SECRET = "test-cloudpayments-secret"
WEBHOOK_URL = "/api/v1/payments/cloudpayments/pay/"
CHECK_URL = "/api/v1/payments/cloudpayments/check/"
OPTIONS_URL = "/api/v1/payments/cloudpayments/options/"


def create_order(**overrides):
    order = SiteOrder.objects.create(
        **{
            "number": f"LP-{uuid4().int % 10**16:016d}",
            "email": "buyer@example.com", "first_name": "Иван", "last_name": "Иванов",
            "phone": "+79001234567", "address": "ул. Ленина, д. 5", "delivery_method": "courier",
            "delivery_price": Decimal("350.50"), "goods_total": Decimal("2400.50"), "total": Decimal("2400.50"),
            "payment_method": "card", "receipt_consent_at": timezone.now(),
            "personal_data_consent_at": timezone.now(), "idempotency_key": uuid4(),
            **overrides,
        },
    )
    order.items.create(
        product=product("Лекало бампера"), name="Лекало бампера для Camry", article="LP123",
        quantity=2, price=Decimal("1200.25"), line_total=Decimal("2400.50"),
    )
    return order


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}},
    CLOUDPAYMENTS_PUBLIC_ID="pk_test", CLOUDPAYMENTS_API_SECRET=SECRET,
    CLOUDPAYMENTS_TAXATION_SYSTEM=1, CLOUDPAYMENTS_VAT=20,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    SHOP_MANAGER_EMAILS=["manager@example.com"], SITE_URL="https://shop.example.com",
)
class PaymentTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner")
        self.order = create_order(user=self.owner)
        self.public_url = f"/api/v1/pay/{self.order.payment_token}/"
        self.owner_url = f"/api/v1/orders/{self.order.number}/payment-data/"

    def post_webhook(self, *, secret=SECRET, form=True, omit_status=False, url=WEBHOOK_URL, **overrides):
        data = {
            "InvoiceId": self.order.number, "Amount": str(self.order.total),
            "TransactionId": 123456, "AccountId": self.order.email,
            "Currency": "RUB", "Status": "Completed", **overrides,
        }
        if omit_status:
            data.pop("Status")
        raw = (urlencode(data) if form else json.dumps(data)).encode()
        signature = base64.b64encode(hmac.digest(secret.encode(), raw, "sha256")).decode()
        content_type = "application/x-www-form-urlencoded" if form else "application/json"
        return self.client.post(url, raw, content_type=content_type, HTTP_CONTENT_HMAC=signature)

    def assert_order_unpaid(self):
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, SiteOrder.Status.NEW)
        self.assertIsNone(self.order.paid_at)

    @override_settings(PAYMENT_LINK_DAYS=7)
    def test_expired_guest_access_rotation_and_owner_access(self):
        from datetime import timedelta
        from django.contrib import admin
        from shop.admin import SiteOrderAdmin

        orders = SiteOrder.objects.filter(pk=self.order.pk)
        orders.update(created_at=timezone.now() - timedelta(days=8))
        self.order.refresh_from_db()
        self.assertFalse(self.order.payment_url)
        for suffix in ("", "invoice/", "payment-data/"):
            self.assertEqual(self.client.get(self.public_url + suffix).status_code, 404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.owner_url).status_code, 200)
        with patch.object(SiteOrderAdmin, "message_user"):
            SiteOrderAdmin(SiteOrder, admin.site).renew_links(None, orders)
        self.order.refresh_from_db()
        self.assertEqual(self.client.get(self.public_url).status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/pay/{self.order.payment_token}/").status_code, 200)

    @override_settings(PAYMENT_LINK_DAYS=7)
    def test_renewed_invoice_link_is_shown_in_admin(self):
        from datetime import timedelta
        from django.contrib import admin
        from shop.admin import SiteOrderAdmin

        model_admin = SiteOrderAdmin(SiteOrder, admin.site)
        order = create_order(payment_method="invoice")
        SiteOrder.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=8))
        order.refresh_from_db()
        self.assertIsNone(model_admin.payment_link(order))
        with patch.object(SiteOrderAdmin, "message_user"):
            model_admin.renew_links(None, SiteOrder.objects.filter(pk=order.pk))
        order.refresh_from_db()
        self.assertEqual(order.payment_url, "")
        self.assertEqual(order.invoice_url, f"https://shop.example.com/api/v1/pay/{order.payment_token}/invoice/")
        self.assertIn(order.invoice_url, model_admin.payment_link(order))

    @override_settings(CLOUDPAYMENTS_ALLOW_TEST_MODE=False)
    def test_sandbox_payment_cannot_pay_production_order(self):
        for flag in (True, 1, "1", "true"):
            with self.subTest(flag=flag):
                self.assertEqual(self.post_webhook(TestMode=flag, url=CHECK_URL, form=False).json(), {"code": 13})
                # Pay: деньги тестовые и уже «списаны» — подтверждаем приём, заказ не оплачиваем.
                self.assertEqual(self.post_webhook(TestMode=flag, form=False).json(), {"code": 0})
                self.assert_order_unpaid()
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("тестовый платёж", mail.outbox[0].body)

    @override_settings(CLOUDPAYMENTS_ALLOW_TEST_MODE=True)
    def test_sandbox_payment_pays_order_during_acceptance(self):
        self.assertEqual(self.post_webhook(TestMode=1, url=CHECK_URL).json(), {"code": 0})
        self.assertEqual(self.post_webhook(TestMode=1).json(), {"code": 0})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, SiteOrder.Status.PAID)

    @override_settings(CLOUDPAYMENTS_ALLOW_TEST_MODE=False)
    def test_live_payment_flags_are_not_test_mode(self):
        for flag in (0, "0", False, "False"):
            with self.subTest(flag=flag):
                self.assertEqual(self.post_webhook(TestMode=flag, url=CHECK_URL, form=False).json(), {"code": 0})
        self.assertEqual(self.post_webhook(TestMode="0").json(), {"code": 0})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, SiteOrder.Status.PAID)

    def test_check_accepts_payable_order_without_paying_it(self):
        self.assertEqual(self.post_webhook(url=CHECK_URL, Status="Authorized").json(), {"code": 0})
        self.assert_order_unpaid()
        self.assertEqual(mail.outbox, [])
        SiteOrder.objects.filter(pk=self.order.pk).update(status=SiteOrder.Status.PAID)
        self.assertEqual(self.post_webhook(url=CHECK_URL).json(), {"code": 13})

    def test_payment_throttle_is_per_buyer_and_skips_ssr_summary(self):
        rates = {"payment_access": "1/min"}
        with patch("shop.views_payments.AccountRateThrottle.THROTTLE_RATES", rates):
            # Сводку заказа запрашивает SSR Nuxt с одного адреса для всех покупателей.
            for _ in range(3):
                self.assertEqual(self.client.get(self.public_url, REMOTE_ADDR="192.0.2.10").status_code, 200)
            data_url = self.public_url + "payment-data/"
            self.assertEqual(self.client.get(data_url, REMOTE_ADDR="192.0.2.10").status_code, 200)
            self.assertEqual(self.client.get(data_url, REMOTE_ADDR="192.0.2.10").status_code, 429)
            self.assertEqual(self.client.get(data_url, REMOTE_ADDR="192.0.2.11").status_code, 200)
            invoice_url = self.public_url + "invoice/"
            self.client.get(invoice_url, REMOTE_ADDR="192.0.2.12")
            self.assertEqual(self.client.get(invoice_url, REMOTE_ADDR="192.0.2.12").status_code, 429)

    def test_signed_webhook_marks_paid_and_repeat_has_no_side_effects(self):
        self.client.force_login(self.owner)
        self.client.handler.enforce_csrf_checks = True
        with patch("shop.tasks.send_site_order_to_1c.apply_async") as enqueue:
            with self.captureOnCommitCallbacks(execute=True):
                response = self.post_webhook()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"code": 0})
                self.assertEqual(mail.outbox, [])
                enqueue.assert_not_called()
            self.order.refresh_from_db()
            self.assertEqual(self.order.status, SiteOrder.Status.PAID)
            self.assertIsNotNone(self.order.paid_at)
            self.assertEqual(self.order.payment_transaction_id, "123456")
            self.assertTrue(self.order.ready_for_1c)
            paid_at = self.order.paid_at
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.post_webhook(form=False).json(), {"code": 0})
                # Повторы уведомления о второй транзакции не множат письма.
                for _ in range(3):
                    self.assertEqual(self.post_webhook(TransactionId=123457).json(), {"code": 0})
            enqueue.assert_called_once_with(args=[self.order.pk], retry=False)
        self.order.refresh_from_db()
        self.assertEqual(self.order.paid_at, paid_at)
        # Вторая транзакция по оплаченному заказу (двойная оплата) — отдельное письмо менеджерам.
        self.assertEqual(len(mail.outbox), 3)
        self.assertEqual([message.to for message in mail.outbox[1:]], [["manager@example.com"]] * 2)
        self.assertIn("123457", mail.outbox[0].body + mail.outbox[1].body + mail.outbox[2].body)
        for message in [m for m in mail.outbox if "123457" not in m.body]:
            self.assertIn("Заказ оплачен", message.subject)
            self.assertIn(self.order.number, message.body)

    def test_webhook_rejects_bad_signature_amount_number_and_payment_details(self):
        # Check отказом отклоняет платёж. Pay принимает только {"code": 0}, иначе повторы до 100 раз:
        # отказ по подписанному Pay виден в логе и письме, ответ всё равно 0.
        for overrides, check_code in (
            ({"secret": "wrong"}, 13), ({"InvoiceId": "LP-999999"}, 10),
            ({"Amount": "2751.00"}, 12), ({"Amount": "2400.51"}, 12), ({"Amount": "sNaN"}, 12),
            ({"Amount": "Infinity"}, 12), ({"Currency": "USD"}, 12),
            ({"AccountId": "other@example.com"}, 11), ({"TransactionId": ""}, 13),
            ({"Status": "Authorized"}, 0), ({"omit_status": True}, 0), ({"OperationType": "Refund"}, 13),
        ):
            with self.subTest(overrides=overrides):
                self.assertEqual(self.post_webhook(url=CHECK_URL, **overrides).json(), {"code": check_code})
                with self.captureOnCommitCallbacks() as callbacks:
                    response = self.post_webhook(**overrides)
                self.assertEqual(response.json(), {"code": 13 if "secret" in overrides else 0})
                self.assert_order_unpaid()
                self.assertEqual(callbacks, [])

    def test_webhook_rejects_canceled_invoice_and_no_receipt_consent(self):
        for changes in ({"status": "canceled"}, {"payment_method": "invoice"}, {"receipt_consent_at": None}):
            with self.subTest(changes=changes):
                SiteOrder.objects.filter(pk=self.order.pk).update(
                    **({"status": "new", "payment_method": "card", "receipt_consent_at": timezone.now()} | changes),
                )
                self.assertEqual(self.post_webhook(url=CHECK_URL).json(), {"code": 13})
                self.assertEqual(self.post_webhook().json(), {"code": 0})
                self.order.refresh_from_db()
                self.assertIsNone(self.order.paid_at)

    def test_rejected_payment_for_a_real_order_is_logged_and_reported_to_managers(self):
        # Уведомление Pay приходит после списания: отказ не возвращает деньги, менеджер должен узнать.
        with self.assertLogs("shop.views_payments", level="ERROR") as logs:
            for _ in range(3):  # CloudPayments может повторить уведомление: письмо одно.
                self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=777).json(), {"code": 0})
        self.assertIn(self.order.number, logs.output[0])
        self.assertIn("777", logs.output[0])
        self.assertEqual([message.to for message in mail.outbox], [["manager@example.com"]])
        self.assertIn(self.order.number, mail.outbox[0].subject)
        self.assertIn("777", mail.outbox[0].body)
        self.assertIn("12", mail.outbox[0].body)

    def test_payment_without_order_is_reported_and_forged_signature_only_warned(self):
        with self.assertLogs("shop.views_payments", level="WARNING") as logs:
            self.assertEqual(self.post_webhook(InvoiceId="LP-999999", TransactionId=555).json(), {"code": 0})
            self.assertEqual(self.post_webhook(secret="wrong").json(), {"code": 13})
        self.assertIn("LP-999999", logs.output[0])
        self.assertTrue(logs.output[1].startswith("WARNING"))
        # Подпись верная — деньги настоящие: менеджер должен найти заказ или вернуть платёж.
        self.assertEqual([message.to for message in mail.outbox], [["manager@example.com"]])
        self.assertIn("Платёж без заказа LP-999999", mail.outbox[0].subject)
        self.assertIn("555", mail.outbox[0].body)

    def test_mail_failure_asks_cloudpayments_to_repeat_until_sent(self):
        with patch("shop.emails.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
            for _ in range(2):
                self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=901).json(), {"code": 13})
        self.assertEqual(mail.outbox, [])
        # Почта восстановилась: очередной повтор CloudPayments доставляет письмо и получает 0.
        self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=901).json(), {"code": 0})
        self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=901).json(), {"code": 0})
        self.assertEqual(len(mail.outbox), 1)
        self.assert_order_unpaid()

    def test_mail_failure_for_payment_without_order_is_repeated_too(self):
        with patch("shop.emails.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
            self.assertEqual(self.post_webhook(InvoiceId="LP-999999").json(), {"code": 13})
        self.assertEqual(self.post_webhook(InvoiceId="LP-999999").json(), {"code": 0})
        self.assertEqual(len(mail.outbox), 1)

    def test_cache_failure_still_sends_letter(self):
        from redis.exceptions import ConnectionError as RedisConnectionError

        with (
            patch("shop.views_payments.cache.get", side_effect=RedisConnectionError),
            patch("shop.views_payments.cache.set", side_effect=RedisConnectionError),
        ):
            self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=902).json(), {"code": 0})
        self.assertEqual(len(mail.outbox), 1)

    def test_each_rejected_transaction_of_one_order_gets_own_letter(self):
        for transaction_id in (911, 912, 911):
            self.assertEqual(self.post_webhook(Amount="2400.51", TransactionId=transaction_id).json(), {"code": 0})
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("911", mail.outbox[0].body)
        self.assertIn("912", mail.outbox[1].body)

    def test_mail_failure_does_not_affect_successful_payment(self):
        with patch("shop.emails.EmailMultiAlternatives.send", side_effect=OSError("SMTP down")):
            with self.captureOnCommitCallbacks(execute=True):
                self.assertEqual(self.post_webhook().json(), {"code": 0})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, SiteOrder.Status.PAID)

    def test_transaction_cannot_pay_two_orders(self):
        self.assertEqual(self.post_webhook().json(), {"code": 0})
        other = create_order()
        self.assertEqual(self.post_webhook(InvoiceId=other.number).json(), {"code": 0})
        other.refresh_from_db()
        self.assertEqual(other.status, SiteOrder.Status.NEW)
        self.assertIsNone(other.paid_at)

    def test_token_payment_data_charges_goods_only_without_delivery_line(self):
        response = self.client.get(self.public_url + "payment-data/")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        data = response.json()
        self.assertEqual(data["public_id"], "pk_test")
        self.assertEqual(data["invoice_id"], self.order.number)
        self.assertEqual(data["account_id"], self.order.email)
        self.assertEqual((data["currency"], data["amount"]), ("RUB", 2400.50))
        self.assertEqual(data["receipt"], {
            "Items": [
                {"label": "Лекало бампера для Camry", "price": 1200.25, "quantity": 2, "amount": 2400.50,
                 "vat": 20, "method": 4, "object": 1},
            ],
            "taxationSystem": 1, "email": self.order.email, "phone": self.order.phone,
            "amounts": {"electronic": 2400.50},
        })
        self.assertEqual(sum(row["amount"] for row in data["receipt"]["Items"]), data["amount"])

    @override_settings(CLOUDPAYMENTS_VAT=None)
    def test_receipt_without_vat(self):
        data = self.client.get(self.public_url + "payment-data/").json()
        self.assertEqual(len(data["receipt"]["Items"]), 1)
        self.assertIsNone(data["receipt"]["Items"][0]["vat"])

    def test_payment_by_number_requires_owner(self):
        self.assertEqual(self.client.get(self.owner_url).status_code, 404)
        self.client.force_login(User.objects.create_user(username="other"))
        self.assertEqual(self.client.get(self.owner_url).status_code, 404)
        self.client.force_login(self.owner)
        response = self.client.get(self.owner_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["invoice_id"], self.order.number)

    def test_public_summary_has_no_contacts_and_unknown_tokens_are_404(self):
        response = self.client.get(self.public_url)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertEqual(response.headers["X-Robots-Tag"], "noindex")
        self.assertEqual(response.json(), {
            "number": self.order.number, "status": "new", "total": 2400.50,
            "items": [{"name": "Лекало бампера для Camry", "quantity": 2, "price": 1200.25}],
        })
        self.assertEqual(self.client.get(f"/api/v1/pay/{uuid4()}/").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/pay/invalid-token/").status_code, 404)

    def test_invalid_order_state_disables_payment(self):
        for changes in (
            {"status": "paid"}, {"status": "canceled"}, {"payment_method": "invoice"},
            {"receipt_consent_at": None}, {"total": Decimal("2750.99")},
        ):
            with self.subTest(changes=changes):
                SiteOrder.objects.filter(pk=self.order.pk).update(
                    **({"status": "new", "payment_method": "card", "receipt_consent_at": timezone.now(),
                       "total": self.order.total} | changes),
                )
                self.assertEqual(self.client.get(self.public_url + "payment-data/").status_code, 409)

    def test_payment_availability_requires_both_keys(self):
        self.assertEqual(self.client.get(OPTIONS_URL).json(), {"public_id": "pk_test"})
        for unset in ("CLOUDPAYMENTS_API_SECRET", "CLOUDPAYMENTS_PUBLIC_ID"):
            with self.subTest(unset=unset), self.settings(**{unset: ""}):
                self.assertEqual(self.client.get(OPTIONS_URL).json(), {"public_id": None})
                self.assertEqual(self.client.get(self.public_url + "payment-data/").status_code, 503)
        with self.settings(CLOUDPAYMENTS_API_SECRET=""):
            self.assertEqual(self.post_webhook().json(), {"code": 13})
        self.assert_order_unpaid()

    def test_order_email_and_admin_show_card_payment_link(self):
        send_order_created_emails(self.order)
        url = f"https://shop.example.com/pay/{self.order.payment_token}/"
        self.assertIn(url, mail.outbox[0].body)
        self.assertIn(url, mail.outbox[0].alternatives[0].content)
        self.assertNotIn(url, mail.outbox[1].body)
        force_admin_login(self.client, User.objects.create_superuser(username="admin"))
        self.assertContains(self.client.get(f"/admin/shop/siteorder/{self.order.pk}/change/"), url)

    def test_schema_includes_payment_and_invoice_routes(self):
        paths = SchemaGenerator().get_schema(public=True)["paths"]
        for action in ("invoice", "payment-data"):
            self.assertEqual(paths[f"/api/v1/orders/{{number}}/{action}/"]["get"]["security"], [{"cookieAuth": []}])
            self.assertEqual(paths[f"/api/v1/pay/{{token}}/{action}/"]["get"]["security"], [{}])
        invoice = paths["/api/v1/orders/{number}/invoice/"]["get"]["responses"]["200"]
        self.assertEqual(invoice["content"]["application/pdf"]["schema"], {"type": "string", "format": "binary"})
        for url in (WEBHOOK_URL, CHECK_URL):
            self.assertIn("200", paths[url]["post"]["responses"])
