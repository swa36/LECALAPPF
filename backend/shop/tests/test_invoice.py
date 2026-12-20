from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth.models import User
from django.db import IntegrityError, transaction
from django.test import TestCase, override_settings
from reportlab.pdfbase.pdfdoc import PDFError

from .test_payments import create_order


@override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class InvoiceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="owner")
        self.order = create_order(
            user=self.owner, payment_method="invoice", receipt_consent_at=None,
            organization="ООО <Ромашка> & партнёры", inn="7707083893",
        )
        self.public_url = f"/api/v1/pay/{self.order.payment_token}/invoice/"
        self.owner_url = f"/api/v1/orders/{self.order.number}/invoice/"

    def create_requisites(self):
        from shop.models import InvoiceSettings

        return InvoiceSettings.objects.create(
            company_name="ООО Лекала|ППФ", inn="4029012345", kpp="402901001",
            address="Калуга, ул. Механизаторов, 40", bank_name="Банк",
            bik="044525225", account="40702810000000000001", corr_account="30101810400000000225",
            vat_rate=Decimal("20.00"),
        )

    def test_invoice_uses_saved_goods_total_and_qr_excludes_delivery(self):
        from shop import invoice

        requisites = self.create_requisites()
        with (
            patch.object(invoice, "QrCodeWidget", wraps=invoice.QrCodeWidget) as qr,
            patch.object(invoice, "Paragraph", wraps=invoice.Paragraph) as paragraph,
        ):
            response = self.client.get(self.public_url, HTTP_ACCEPT="application/pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Content-Type"], "application/pdf")
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn(f"{self.order.number}.pdf", response.headers["Content-Disposition"])
        self.assertTrue(b"".join(response.streaming_content).startswith(b"%PDF"))
        text = "\n".join(call.args[0] for call in paragraph.call_args_list)
        self.assertIn("2 400,50", text)
        self.assertIn("400,08", text)
        self.assertIn("ООО &lt;Ромашка&gt; &amp; партнёры", text)
        self.assertNotIn("2 751,00", text)
        self.assertNotIn("350,50", text)
        fields = qr.call_args.args[0].split("|")
        self.assertEqual(fields[0], "ST00012")
        self.assertIn("Name=ООО Лекала ППФ", fields)
        self.assertIn(f"PersonalAcc={requisites.account}", fields)
        self.assertIn("Sum=240050", fields)

    def test_invoice_by_number_requires_owner_and_settings(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(self.owner_url).status_code, 404)
        self.assertEqual(self.client.get(self.public_url).status_code, 404)
        self.create_requisites()
        self.assertEqual(self.client.get(self.owner_url).status_code, 200)
        self.client.force_login(User.objects.create_user(username="other"))
        self.assertEqual(self.client.get(self.owner_url).status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get(self.owner_url).status_code, 404)

    def test_invalid_invoice_orders_are_hidden(self):
        self.create_requisites()
        for changes in (
            {"status": "canceled"}, {"payment_method": "card"},
            {"inn": None}, {"goods_total": Decimal("0.00")},
        ):
            with self.subTest(changes=changes):
                type(self.order).objects.filter(pk=self.order.pk).update(
                    **({"status": "new", "payment_method": "invoice", "inn": self.order.inn,
                       "goods_total": self.order.goods_total} | changes),
                )
                self.assertEqual(self.client.get(self.public_url).status_code, 404)

    def test_settings_are_singleton(self):
        requisites = self.create_requisites()
        self.assertEqual(requisites.pk, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            type(requisites).objects.bulk_create([type(requisites)(pk=2)])

    def test_pdf_generation_error_is_hidden(self):
        self.create_requisites()
        with (
            patch("shop.views_payments.build_invoice_pdf", side_effect=PDFError("Ошибка шрифта")),
            self.assertLogs("shop.views_payments", level="ERROR"),
        ):
            response = self.client.get(self.public_url)
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"detail": "Заказ не найден."})


class InvoiceSignerTests(TestCase):
    def test_signer_line_is_built_from_company_name(self):
        from shop.invoice import _signer

        self.assertEqual(_signer("ИП Прокопов Денис Сергеевич"), ("Индивидуальный предприниматель", "Прокопов Д. С."))
        self.assertEqual(
            _signer("Индивидуальный предприниматель Иванов Иван"), ("Индивидуальный предприниматель", "Иванов И."),
        )
        self.assertEqual(_signer("ООО Лекала"), ("Руководитель", ""))
