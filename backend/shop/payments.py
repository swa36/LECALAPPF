import base64
import hmac
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from .emails import send_order_paid_emails
from .models import SiteOrder
from .tasks import send_site_order_to_1c


def cloudpayments_public_id():
    if settings.CLOUDPAYMENTS_API_SECRET:
        return settings.CLOUDPAYMENTS_PUBLIC_ID or None
    return None


def valid_cloudpayments_signature(body: bytes, signature: str) -> bool:
    secret = settings.CLOUDPAYMENTS_API_SECRET
    if not secret or not signature:
        return False
    try:
        received = base64.b64decode(signature, validate=True)
    except ValueError:
        return False
    return hmac.compare_digest(received, hmac.digest(secret.encode(), body, "sha256"))


def _receipt_line(label, price, quantity, amount, subject):
    return {
        "label": label, "price": price, "quantity": quantity, "amount": amount,
        # Теги ФФД 1214 и 1212: полный расчёт, товар (1) или услуга (4).
        "vat": settings.CLOUDPAYMENTS_VAT, "method": 4, "object": subject,
    }


def build_payment_data(order, public_id):
    items = [
        _receipt_line(item.name, item.price, item.quantity, item.line_total, subject=1)
        for item in order.items.all()
    ]
    if not items or any(
        row["quantity"] < 1 or row["price"] <= 0 or row["price"] * row["quantity"] != row["amount"]
        for row in items
    ):
        raise ValueError("Неверные позиции чека.")

    goods_total = sum((row["amount"] for row in items), Decimal("0.00"))
    if (
        goods_total != order.goods_total or order.delivery_price < 0
        or goods_total + order.delivery_price != order.total
    ):
        raise ValueError("Сумма чека не совпадает с суммой заказа.")
    if order.delivery_price > 0:
        items.append(_receipt_line("Доставка", order.delivery_price, 1, order.delivery_price, subject=4))
    return {
        "public_id": public_id,
        "description": f"Оплата заказа № {order.number}",
        "amount": order.total,
        "currency": "RUB",
        "invoice_id": order.number,
        "account_id": order.email,
        "receipt": {
            "Items": items,
            "taxationSystem": settings.CLOUDPAYMENTS_TAXATION_SYSTEM,
            "email": order.email,
            "phone": order.phone,
            "amounts": {"electronic": order.total},
        },
    }


def mark_paid(order, amount: Decimal, transaction_id: str) -> bool:
    if not amount.is_finite() or amount <= 0 or not transaction_id or len(transaction_id) > 64:
        return False

    paid_at = timezone.now()
    try:
        with transaction.atomic():
            # Условие UPDATE проверяется снова после ожидания записи конкурирующего webhook.
            updated = SiteOrder.objects.filter(
                pk=order.pk, total=amount, status=SiteOrder.Status.NEW,
                payment_method=SiteOrder.PaymentMethod.CARD, receipt_consent_at__isnull=False,
            ).update(status=SiteOrder.Status.PAID, paid_at=paid_at, payment_transaction_id=transaction_id)
            if not updated:
                return False
            order.status = SiteOrder.Status.PAID
            order.paid_at = paid_at
            order.payment_transaction_id = transaction_id
            transaction.on_commit(
                lambda: send_site_order_to_1c.apply_async(args=[order.pk], retry=False), robust=True,
            )
            transaction.on_commit(lambda: send_order_paid_emails(order), robust=True)
    except IntegrityError:
        if SiteOrder.objects.filter(payment_transaction_id=transaction_id).exists():
            return False
        raise
    return True
