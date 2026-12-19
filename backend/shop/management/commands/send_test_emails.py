"""Тестовые письма магазина на один адрес: как их увидят покупатель и менеджер.

    manage.py send_test_emails swa36@yandex.ru

Заказ выдуманный и в базу не пишется; в письмах плашка «Тестовое письмо», в теме — [Тест].
"""
from decimal import Decimal
from uuid import uuid4

from django.core.management.base import BaseCommand
from django.utils import timezone

from shop.emails import invoice_attachment, order_created_context, send_shop_email
from shop.models import SiteOrder, SiteOrderItem


ITEMS = (
    ("Лекала PPF салона Toyota Camry XV70 (2017-2024)", "LP-CAM70-S", "2400.50", 1),
    ("Защитное стекло экрана мультимедиа BMW X7 (I) (2019-2022)", "LP-BMWX7-G", "1890.00", 2),
)


def sample_order(**fields):
    items = [
        SiteOrderItem(name=name, article=article, price=Decimal(price), quantity=quantity,
                      line_total=Decimal(price) * quantity)
        for name, article, price, quantity in ITEMS
    ]
    total = sum(item.line_total for item in items)
    order = SiteOrder(**{
        "number": "LP-ТЕСТ", "email": "buyer@example.com", "first_name": "Иван", "last_name": "Иванов",
        "phone": "+79001234567", "city": "Москва", "provider": "cdek", "delivery_method": "point",
        "point_address": "107061, Москва, ул. 9-я Рота, 14", "delivery_price": Decimal("345.00"),
        "goods_total": total, "total": total, "payment_method": "card", "status": "new",
        "created_at": timezone.now(), "payment_token": uuid4(), "comment": "Позвоните, пожалуйста, перед отправкой.",
        **fields,
    })
    return order, items


class Command(BaseCommand):
    help = "Отправить тестовые письма о заказе (покупателю и менеджеру) на указанный адрес."

    def add_arguments(self, parser):
        parser.add_argument("to", help="Адрес, на который придут все тестовые письма.")

    def handle(self, *args, to, **options):
        card, card_items = sample_order()
        invoice, invoice_items = sample_order(
            payment_method="invoice", organization="ООО «Пробная организация»", inn="7707083893",
            delivery_method="courier", address="Москва, ул. Ленина, д. 5, кв. 12", point_address="",
        )
        attachment = invoice_attachment(invoice, invoice_items)
        letters = (
            ("order_created", "покупателю, оплата картой", card, card_items, []),
            ("order_created", "покупателю, оплата по счёту", invoice, invoice_items, [attachment] if attachment else []),
            ("order_created_manager", "менеджеру о новом заказе", card, card_items, []),
            ("order_paid", "об оплате", card, card_items, []),
        )
        for template, title, order, items, attachments in letters:
            context = {**order_created_context(order, items), "is_test": True, "invoice_attached": bool(attachments)}
            send_shop_email(template, [to], context, attachments)
            self.stdout.write(f"Отправлено: {title}{' (со счётом во вложении)' if attachments else ''}")
