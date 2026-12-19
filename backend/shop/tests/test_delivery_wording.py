from decimal import Decimal
from io import StringIO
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


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend", SHOP_MANAGER_EMAILS=["manager@example.com"],
    SITE_URL="https://shop.example.com",
)
class OrderEmailTests(TestCase):
    def create_requisites(self):
        from shop.models import InvoiceSettings

        InvoiceSettings.objects.create(
            company_name="ИП Прокопов Денис Сергеевич", inn="402916149469", address="Калуга", bank_name="Банк",
            bik="044525225", account="40702810000000000001", corr_account="30101810400000000225",
        )

    def test_invoice_order_letter_carries_the_invoice_and_manager_letter_does_not(self):
        self.create_requisites()
        order = create_order(payment_method="invoice", organization="ООО Ромашка", inn="7707083893")
        send_order_created_emails(order)
        buyer, manager = mail.outbox
        self.assertEqual(buyer.to, ["buyer@example.com"])
        [(filename, content, mimetype)] = buyer.attachments
        self.assertEqual((filename, mimetype), (f"schet_{order.number}.pdf", "application/pdf"))
        self.assertTrue(content.startswith(b"%PDF"))
        self.assertIn("во вложении", buyer.body)
        self.assertEqual(manager.attachments, [])
        self.assertIn("/admin/shop/siteorder/", manager.alternatives[0][0])

    def test_card_order_letter_has_pay_button_and_shop_contacts(self):
        order = create_order()
        send_order_created_emails(order)
        html = mail.outbox[0].alternatives[0][0]
        self.assertIn(f"https://shop.example.com/pay/{order.payment_token}/", html)
        self.assertIn("Оплатить заказ", html)
        self.assertIn("+7 (900) 572-92-29", html)
        self.assertEqual(mail.outbox[0].attachments, [])

    def test_invoice_without_requisites_still_sends_letter(self):
        send_order_created_emails(create_order(payment_method="invoice", organization="ООО", inn="7707083893"))
        self.assertEqual(mail.outbox[0].attachments, [])
        self.assertIn("пришлём отдельным письмом", mail.outbox[0].body)

    def test_test_emails_command_sends_marked_letters_to_one_address(self):
        from django.core.management import call_command

        self.create_requisites()
        call_command("send_test_emails", "tester@example.com", stdout=StringIO())
        self.assertEqual({tuple(message.to) for message in mail.outbox}, {("tester@example.com",)})
        self.assertTrue(all(message.subject.startswith("[Тест]") for message in mail.outbox))
        self.assertTrue(all("Тестовое письмо" in message.alternatives[0][0] for message in mail.outbox))
        self.assertEqual(sum(bool(message.attachments) for message in mail.outbox), 1)
        from shop.models import SiteOrder

        self.assertFalse(SiteOrder.objects.exists())
