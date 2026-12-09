# Avito Orders and 1C Delivery Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Reliably import new Avito orders, preserve their lines, and deliver unsent orders to 1C.

**Architecture:** Harden the Avito client and Celery task around stable `marketplaceId` idempotency. The task creates `OrderAvito` and generic product-backed rows from the feed identifier (`Product.code_1C`); the current 1C serializer is reused after Avito joins the shared polling and delivery tasks.

**Tech Stack:** Django 5.2 models/tests, Celery shared tasks, requests, existing `OrderMarketplaceTo1C` integration.

## Global Constraints

- Ozon is out of scope.
- Avito requests use only `on_confirmation`.
- Unknown item IDs must not discard a valid order.
- `exchange_1c` changes only after a successful 1C response.

---

### Task 1: Make Avito client failures safe

**Files:**
- Modify: `src/lekala_class/class_marketplace/Avito.py`
- Modify: `avito/tests.py`

**Interfaces:**
- Produces: `AvitoExchange.get_order() -> dict`, returning `{'orders': []}` after authentication or network failures.

- [ ] **Step 1: Write failing client tests**

```python
@patch.object(AvitoExchange, 'get_token', side_effect=Exception('auth failed'))
def test_get_order_returns_empty_after_token_failure(self, token):
    self.assertEqual(AvitoExchange().get_order(), {'orders': []})

@patch.object(AvitoExchange, '_request', side_effect=Exception('network failed'))
def test_get_order_returns_empty_after_request_failure(self, request):
    self.assertEqual(AvitoExchange().get_order(), {'orders': []})
```

- [ ] **Step 2: Verify tests fail**

Run: `python manage.py test avito.tests -v 2`

Expected: FAIL because exceptions escape `get_order`.

- [ ] **Step 3: Implement guarded retrieval**

```python
def get_order(self, save_to_file=False):
    try:
        token = self.get_token()
        response = self._request(
            'GET', '/order-management/1/orders',
            params={'statuses': 'on_confirmation'},
            extra_headers={'Authorization': f'Bearer {token}'},
        )
    except Exception:
        logger.exception('Avito orders request failed')
        return {'orders': []}
    return response or {'orders': []}
```

Add a module logger and remove the response `print`.

- [ ] **Step 4: Verify tests pass and commit**

Run: `python manage.py test avito.tests -v 2`

Expected: PASS.

```bash
git add avito/tests.py src/lekala_class/class_marketplace/Avito.py
git commit -m "Сделать получение заказов Avito устойчивым"
```

### Task 2: Correct Avito order import

**Files:**
- Modify: `avito/tasks.py`
- Modify: `src/lekala_class/class_marketplace/BaseMarketPlace.py`
- Modify: `avito/tests.py`

**Interfaces:**
- Consumes: `AvitoExchange.get_order() -> {'orders': list[dict]}`.
- Produces: `getOrderAvito() -> dict[str, int]` and Avito support in `number_to_1c()`.

- [ ] **Step 1: Write failing task tests**

```python
@patch('avito.tasks.AvitoExchange.get_order')
def test_import_creates_order_lines_and_total(self, get_order):
    get_order.return_value = {'orders': [{'marketplaceId': 'A-1', 'items': [
        {'id': self.product.code_1C, 'title': 'Ad', 'count': 2, 'prices': {'price': 500}},
    ]}]}
    getOrderAvito()
    order = OrderAvito.objects.get(number_avito='A-1')
    self.assertEqual(order.price, 1000)
    self.assertEqual(order.items.get().product, self.product)

@patch('avito.tasks.AvitoExchange.get_order')
def test_import_keeps_unknown_item_and_skips_duplicate(self, get_order):
    get_order.return_value = {'orders': [{'marketplaceId': 'A-2', 'items': [
        {'id': 'UNKNOWN', 'title': 'Unknown ad', 'prices': {'price': 300}},
    ]}]}
    getOrderAvito(); getOrderAvito()
    self.assertEqual(OrderAvito.objects.filter(number_avito='A-2').count(), 1)
    self.assertIsNone(OrderAvito.objects.get().items.get().product)
```

- [ ] **Step 2: Verify tests fail**

Run: `python manage.py test avito.tests -v 2`

Expected: FAIL because the task uses invalid `number_order` and numeric sequencing does not cover Avito.

- [ ] **Step 3: Implement atomic, idempotent import**

```python
@shared_task
def getOrderAvito():
    created = 0
    avito = AvitoExchange()
    for raw_order in avito.get_order().get('orders', []):
        order_id = str(raw_order.get('marketplaceId') or '')
        if not order_id or OrderAvito.objects.filter(number_avito=order_id).exists():
            continue
        with transaction.atomic():
            order = OrderAvito.objects.create(number_avito=order_id, number_1C=avito.number_to_1c())
            for raw_item in raw_order.get('items', []):
                product = Product.objects.filter(code_1C=raw_item.get('id')).first()
                ItemInOrderAvito.objects.create(
                    order_num=order,
                    product=product,
                    name_advertisement_item=raw_item.get('title', ''),
                    price=raw_item.get('prices', {}).get('price', 0),
                    quantity=raw_item.get('count', 1),
                )
            order.price = sum(item.total_price for item in order.items.all())
            order.save(update_fields=['price'])
            created += 1
    return {'created': created}
```

Set item title, price and quantity from the API. Add the `AvitoExchange` branch to `number_to_1c`, seeded by `AV00-000000`. Log unexpected per-order errors while allowing later orders to continue.

- [ ] **Step 4: Verify tests pass and commit**

Run: `python manage.py test avito.tests -v 2`

Expected: PASS.

```bash
git add avito/tasks.py avito/tests.py src/lekala_class/class_marketplace/BaseMarketPlace.py
git commit -m "Исправить импорт заказов Avito"
```

### Task 3: Include Avito in polling and 1C delivery

**Files:**
- Modify: `order/tasks.py`
- Modify: `order/tests.py`

**Interfaces:**
- Consumes: `getOrderAvito.delay()`, `OrderAvito(exchange_1c=False)`, `OrderMarketplaceTo1C.send_to_1c()`.
- Produces: Avito participation in `get_all_new_order` and `order_change`.

- [ ] **Step 1: Write failing orchestration tests**

```python
@patch('order.tasks.getOrderAvito.delay')
def test_get_all_new_order_queues_avito(self, avito_delay):
    get_all_new_order()
    avito_delay.assert_called_once()

@patch('order.tasks.OrderMarketplaceTo1C.send_to_1c', return_value=True)
def test_order_change_sends_unsent_avito(self, send):
    OrderAvito.objects.create(number_avito='A-3', number_1C='AV00-000001')
    order_change()
    send.assert_called_once()
```

- [ ] **Step 2: Verify tests fail**

Run: `python manage.py test order.tests -v 2`

Expected: FAIL because Avito is omitted.

- [ ] **Step 3: Add Avito to shared tasks**

```python
from order.models import OrderAvito, OrderOzon, OrderWB, OrderYM, OrderAli
from avito.tasks import getOrderAvito

order_avito = OrderAvito.objects.filter(exchange_1c=False)
order_list = [order_avito, order_ozon, order_wb, order_ya, order_ali]

def get_all_new_order():
    getOrderAvito.delay()
    get_new_order_wb.delay()
    get_order_ali.delay()
    get_order_info_ya.delay()
```

Keep `OrderMarketplaceTo1C` unchanged: it already includes the Avito mapping and only marks `exchange_1c` after a valid response.

- [ ] **Step 4: Verify full behavior and commit**

Run: `python manage.py test avito order -v 2`

Expected: PASS.

```bash
git add order/tasks.py order/tests.py
git commit -m "Передавать заказы Avito в 1С"
```
