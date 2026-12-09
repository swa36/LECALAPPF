from decimal import Decimal
from unittest.mock import patch

from django.core import mail
from django.test import TestCase, override_settings

from shop.emails import send_order_created_emails

from .test_payments import create_order


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SHOP_MANAGER_EMAILS=[])
class DeliveryWordingTests(TestCase):
    """Доставку всегда платит покупатель: у самовывоза нет строки «Доставка: 0 ₽» и «оплачивается при получении»."""

    def buyer_email(self, **overrides):
        send_order_created_emails(create_order(**overrides))
        message = mail.outbox[-1]
        return message.body, message.alternatives[0][0]

    def test_pickup_email_says_pickup_without_delivery_price(self):
        for text in self.buyer_email(
            delivery_method="pickup", delivery_price=Decimal("0.00"), total=Decimal("2400.50"), payment_method="invoice",
            address="248008, Калуга, ул. Механизаторов, 40",
        ):
            self.assertIn("Самовывоз", text)
            self.assertNotIn("Доставка: 0", text)
            self.assertNotIn("при получении", text)

    def test_courier_email_shows_estimate_paid_on_receipt_and_goods_to_pay(self):
        for method in ("invoice", "card"):
            body, html = self.buyer_email(payment_method=method)
            for text in (body, html):
                with self.subTest(method=method):
                    self.assertIn("≈ 350,50 ₽, оплачивается при получении", text)
                    self.assertIn("К оплате", text)
                    self.assertNotIn("2751", text.replace(" ", "").replace(" ", ""))

    def test_invoice_pdf_mentions_delivery_payment_only_for_carrier_orders(self):
        from shop import invoice
        from shop.models import InvoiceSettings

        requisites = InvoiceSettings.objects.create(
            company_name="ООО Лекала", inn="4029012345", address="Калуга", bank_name="Банк",
            bik="044525225", account="40702810000000000001", corr_account="30101810400000000225",
        )
        for method, expected in (("courier", True), ("pickup", False)):
            with self.subTest(method=method), patch.object(invoice, "Paragraph", wraps=invoice.Paragraph) as paragraph:
                order = create_order(payment_method="invoice", delivery_method=method, organization="ООО", inn="7707083893")
                invoice.build_invoice_pdf(order, requisites)
                text = "\n".join(call.args[0] for call in paragraph.call_args_list)
                self.assertEqual("Доставка оплачивается при получении" in text, expected)
