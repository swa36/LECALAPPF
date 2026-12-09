# AliExpress Catalog Reconciliation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Safely reconcile local products and AliExpress cards, removing stale cards and restoring valid cards with positive stock.

**Architecture:** Extend the existing `AliExpress` wrapper with list/delete/online operations. The `reconcile_ali` command computes all actions first and makes no remote or database change unless invoked with `--execute`.

**Tech Stack:** Django 5.2, Django management commands/tests, requests.

## Global Constraints

- Ozon is out of scope.
- Default command mode is dry-run with no mutations.
- Local `AliData` is removed only after a confirmed Ali deletion.
- Offline cards return online only after a successful stock update.

---

### Task 1: Add reconciliation API methods

**Files:**
- Modify: `src/lekala_class/class_marketplace/AliExpress.py`
- Test: `aliexpress/tests.py`

**Interfaces:**
- Produces: `get_all_products() -> list[dict]`, `delete_products(ids: list[str]) -> bool`, `set_online(ids: list[str]) -> bool`.

- [ ] **Step 1: Write failing tests**

```python
@patch.object(AliExpress, '_request')
def test_reads_all_ali_pages(self, request):
    request.side_effect = [{'data': [{'id': '1'}]}]
    self.assertEqual(AliExpress().get_all_products(), [{'id': '1'}])

@patch.object(AliExpress, '_request', return_value=None)
def test_delete_reports_api_failure(self, request):
    self.assertFalse(AliExpress().delete_products(['1']))
```

- [ ] **Step 2: Verify tests fail**

Run: `python manage.py test aliexpress.tests -v 2`

Expected: FAIL because methods are absent.

- [ ] **Step 3: Implement the API methods**

```python
def get_all_products(self):
    result, last_product_id = [], None
    while True:
        body = {'limit': 50, 'filter': {}}
        if last_product_id:
            body['last_product_id'] = last_product_id
        page = (self._request('POST', 'api/v1/scroll-short-product-by-filter', data=body) or {}).get('data', [])
        result.extend(page)
        if len(page) < 50:
            return result
        last_product_id = page[-1]['id']
```

Implement shared 20-item batch execution for delete and online endpoints. Return `False` if any batch returns no response. Preserve `delete_ali` as a wrapper so existing calls continue to work.

- [ ] **Step 4: Verify tests pass**

Run: `python manage.py test aliexpress.tests -v 2`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add aliexpress/tests.py src/lekala_class/class_marketplace/AliExpress.py
git commit -m "Добавить операции сверки AliExpress"
```

### Task 2: Implement the dry-run-first command

**Files:**
- Create: `aliexpress/management/__init__.py`
- Create: `aliexpress/management/commands/__init__.py`
- Create: `aliexpress/management/commands/reconcile_ali.py`
- Modify: `aliexpress/tests.py`

**Interfaces:**
- Consumes: Ali client methods; `Product.code_1C`, `Product.stock`, and `AliData`.
- Produces: `python manage.py reconcile_ali [--execute]`.

- [ ] **Step 1: Write failing command tests**

```python
@patch('aliexpress.management.commands.reconcile_ali.AliExpress')
def test_dry_run_does_not_delete_stale_card(self, ali_cls):
    ali_cls.return_value.get_all_products.return_value = [{'id': '100', 'sku': [{'code': 'MISSING'}]}]
    call_command('reconcile_ali', stdout=StringIO())
    ali_cls.return_value.delete_products.assert_not_called()

@patch('aliexpress.management.commands.reconcile_ali.AliExpress')
def test_execute_keeps_linked_duplicate(self, ali_cls):
    AliData.objects.create(product=self.product, id_ali=2)
    ali_cls.return_value.get_all_products.return_value = [
        {'id': '1', 'sku': [{'code': self.product.code_1C}], 'ali_created_at': '2026-01-01'},
        {'id': '2', 'sku': [{'code': self.product.code_1C}], 'ali_created_at': '2026-02-01'},
    ]
    ali_cls.return_value.delete_products.return_value = True
    call_command('reconcile_ali', '--execute')
    ali_cls.return_value.delete_products.assert_called_once_with(['1'])
```

- [ ] **Step 2: Verify tests fail**

Run: `python manage.py test aliexpress.tests -v 2`

Expected: FAIL because `reconcile_ali` is absent.

- [ ] **Step 3: Build and print the reconciliation plan**

```python
def handle(self, *args, **options):
    plan = self._build_plan(AliExpress().get_all_products())
    self._write_plan(plan)
    if options['execute']:
        self._apply_plan(plan)
```

Group cards by first `sku[].code`. Mark for deletion cards without SKU, cards whose code is absent from `Product.code_1C`, and duplicates. Keep `AliData.id_ali` when linked; otherwise keep the earliest `ali_created_at`. Include only positive-stock products in `stock_updates`; mark offline kept cards for later online restoration.

- [ ] **Step 4: Apply the plan safely**

```python
if client.delete_products(plan['delete_ids']):
    AliData.objects.filter(id_ali__in=plan['delete_ids']).delete()

for product, remote_id in plan['surviving_links']:
    AliData.objects.update_or_create(product=product, defaults={'id_ali': remote_id})
```

Update stock in 1,000-item batches. Collect offline IDs only from successful stock batches, then call `set_online`. Print counts for missing SKU, missing local products, duplicates, stock updates, online restores, and failed batches.

- [ ] **Step 5: Verify tests pass**

Run: `python manage.py test aliexpress.tests -v 2`

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add aliexpress/management aliexpress/tests.py
git commit -m "Добавить безопасную сверку AliExpress"
```

### Task 3: Cover safety boundaries

**Files:**
- Modify: `aliexpress/tests.py`

- [ ] **Step 1: Write failing tests for remote errors**

```python
def test_failed_delete_keeps_ali_link(self):
    self.client.delete_products.return_value = False
    call_command('reconcile_ali', '--execute')
    self.assertTrue(AliData.objects.filter(product=self.product).exists())

def test_failed_stock_update_does_not_restore_card(self):
    self.client.update_stock.return_value = False
    call_command('reconcile_ali', '--execute')
    self.client.set_online.assert_not_called()
```

- [ ] **Step 2: Verify failure, implement guards, and verify success**

Run: `python manage.py test aliexpress.tests -v 2`

Expected: FAIL before guards, then PASS after preserving local links and excluding failed batches from `set_online`.

- [ ] **Step 3: Run regression suite and commit**

Run: `python manage.py test aliexpress catalog order -v 2`

Expected: PASS.

```bash
git add aliexpress/tests.py
git commit -m "Проверить безопасные ошибки сверки AliExpress"
```

