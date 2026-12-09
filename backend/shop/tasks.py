from celery import shared_task
from django.db import transaction
from django.db.models import Q

from src.lekala_class.class_1C.ExchangeOrder1CtoMarket import OrderMarketplaceTo1C

from .models import SiteOrder


@shared_task(ignore_result=True)
@transaction.atomic
def send_site_order_to_1c(order_id):
    # Периодическая задача, очередь и админка могут выбрать один заказ одновременно.
    order = SiteOrder.objects.select_for_update(skip_locked=True).filter(pk=order_id, exchange_1c=False).first()
    if order is None or not order.ready_for_1c:
        return False
    return OrderMarketplaceTo1C(order).send_to_1c()


def send_site_orders_to_1c():
    pending = SiteOrder.objects.filter(exchange_1c=False).filter(
        Q(payment_method=SiteOrder.PaymentMethod.INVOICE) | Q(status=SiteOrder.Status.PAID),
    )
    for order_id in pending.order_by("pk").values_list("pk", flat=True):
        send_site_order_to_1c(order_id)
