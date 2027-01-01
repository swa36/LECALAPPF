from celery import shared_task
from django.core.cache import cache

from src.lekala_class.class_1C.ExchangeOrder1CtoMarket import ORDER_TIMEOUT_SECONDS, OrderMarketplaceTo1C

from .emails import send_order_created_emails
from .models import SiteOrder


@shared_task(ignore_result=True)
def send_site_order_to_1c(order_id):
    # Периодическая задача, очередь и админка могут выбрать один заказ одновременно. Строку в базе не блокируем:
    # 1С отвечает до минуты, а покупатель в это время платит, и подтверждение оплаты ждало бы вместе с ней.
    lock = f"shop:order-to-1c:{order_id}"
    if not cache.add(lock, 1, timeout=ORDER_TIMEOUT_SECONDS * 2):
        return False
    try:
        order = SiteOrder.objects.filter(pk=order_id, exchange_1c=False).first()
        if order is None or not order.ready_for_1c:
            return False
        return OrderMarketplaceTo1C(order).send_to_1c()
    finally:
        cache.delete(lock)


@shared_task(ignore_result=True)
def send_order_created_emails_task(order_id):
    order = SiteOrder.objects.filter(pk=order_id).first()
    if order is None:
        return False
    send_order_created_emails(order)
    return True


def send_site_orders_to_1c():
    pending = SiteOrder.objects.filter(exchange_1c=False).exclude(status=SiteOrder.Status.CANCELED)
    for order_id in pending.order_by("pk").values_list("pk", flat=True):
        send_site_order_to_1c(order_id)
