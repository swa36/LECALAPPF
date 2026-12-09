from django.contrib.contenttypes.models import ContentType
from django.test import TestCase

from catalog.models import Product
from onec_stub.models import StubOrder
from onec_stub.tests.helpers import StubCatalogMixin
from onec_stub.transport import route_requests_to_stub
from order.models import ItemInOrderOzon, OrderOzon
from src.lekala_class.class_1C.ExchangeOrder1CtoMarket import OrderMarketplaceTo1C


class StubOrderTest(StubCatalogMixin, TestCase):
    def test_order_created_and_duplicate_detected(self):
        product = self.add_product("Плёнка", "P1")
        order = OrderOzon.objects.create(number_ozon="123456789", price=1991)
        ItemInOrderOzon.objects.create(order_num=order, content_type=ContentType.objects.get_for_model(Product),
                                       object_id=str(product.id), product=product, quantity=1, price=1991)
        with route_requests_to_stub():
            self.assertTrue(OrderMarketplaceTo1C(order).send_to_1c())
            order.exchange_1c = False
            order.save(update_fields=["exchange_1c"])
            self.assertTrue(OrderMarketplaceTo1C(order).send_to_1c())
        stored = StubOrder.objects.get()
        self.assertEqual(stored.number, "OZ00-123456789")
        self.assertEqual(stored.body["Покупатель"], "OZON 123456789")
        order.refresh_from_db()
        self.assertTrue(order.exchange_1c)

    def test_order_without_items_rejected(self):
        import base64, json
        from django.conf import settings
        auth = "Basic " + base64.b64encode(f"{settings.LOGIN_1C}:{settings.PASSWORD_1C}".encode()).decode()
        response = self.client.post("/onec-stub/hs/prokopov/order",
                                    json.dumps({"Покупатель": "X", "Товары": []}, ensure_ascii=False).encode(),
                                    content_type="application/json; charset=utf-8", HTTP_AUTHORIZATION=auth)
        self.assertEqual(response.status_code, 400)
