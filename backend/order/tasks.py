from celery import shared_task
from order.models import OrderAvito, OrderOzon, OrderWB, OrderYM, OrderAli
from src.lekala_class.class_1C.ExchangeOrder1CtoMarket import OrderMarketplaceTo1C
from avito.tasks import getOrderAvito
from wildberries.tasks import get_new_order_wb
from aliexpress.tasks import get_order_ali
from shop.tasks import send_site_orders_to_1c
# from yamarket.tasks import get_order_info_ya
@shared_task
def order_change():
    order_avito = OrderAvito.objects.filter(exchange_1c=False)
    order_ozon = OrderOzon.objects.filter(exchange_1c=False)
    order_ali = OrderAli.objects.filter(exchange_1c=False)
    order_wb = OrderWB.objects.filter(exchange_1c=False)
    order_ya = OrderYM.objects.filter(exchange_1c=False)
    order_list = [order_avito, order_ozon, order_wb, order_ya, order_ali]
    for orders in order_list:
        for order in orders:
            order_exchange = OrderMarketplaceTo1C(order)
            order_exchange.send_to_1c()
    send_site_orders_to_1c()
            
@shared_task
def get_all_new_order():
    getOrderAvito.delay()
    get_new_order_wb.delay()
    get_order_ali.delay()
    # С Яндекс.Маркетом больше не работаем: его API отвечает 403 на каждый
    # запрос, а задача крутилась в расписании каждые 5 минут. Сама задача и
    # модель OrderYM оставлены — в них лежит история заказов.
    # get_order_info_ya.delay()
