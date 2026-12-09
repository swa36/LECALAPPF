# AliExpress Reconciliation Logging and Timeout Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `reconcile_ali --execute` observable and prevent a stalled AliExpress HTTP request from blocking it indefinitely.

**Architecture:** Add a finite request timeout and explicit request-error handling in the shared marketplace transport. Split reconciliation deletion into 20-card calls so the management command can print before/after results for every remote operation; log each stock and online batch with its result.

**Tech Stack:** Django 5.2 management commands, requests, Django TestCase.

## Global Constraints

- `reconcile_ali` remains dry-run unless `--execute` is supplied.
- Local `AliData` links are deleted only for a confirmed successful remote deletion batch.
- No request or log output may include `ALI_KEY`.
- Each external HTTP call must have a finite timeout.

---

### Task 1: Bound marketplace requests

**Files:**
- Modify: `src/lekala_class/class_marketplace/BaseMarketPlace.py`
- Test: `aliexpress/tests.py`

**Interfaces:**
- Produces: `_request(...)` returns `None` after a `requests.RequestException` and prints the method, URL and exception class.

- [ ] **Step 1: Write failing test**

```python
@patch('src.lekala_class.class_marketplace.BaseMarketPlace.requests.request')
def test_request_timeout_is_reported_and_returns_none(self, request):
    request.side_effect = requests.exceptions.Timeout('timed out')

    self.assertIsNone(AliExpress().update_stock(data=[]))
    self.assertEqual(request.call_args.kwargs['timeout'], 30)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python manage.py test aliexpress.tests.AliExpressReconciliationTests.test_request_timeout_is_reported_and_returns_none -v 2`

Expected: FAIL because request exceptions are not handled and no timeout is passed.

- [ ] **Step 3: Write minimal implementation**

```python
request_kwargs['timeout'] = 30
try:
    response = requests.request(**request_kwargs)
except requests.RequestException as error:
    print(f'HTTP request failed for {method} {url}: {error.__class__.__name__}: {error}')
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python manage.py test aliexpress.tests.AliExpressReconciliationTests.test_request_timeout_is_reported_and_returns_none -v 2`

Expected: PASS.

### Task 2: Report execution progress and outcomes

**Files:**
- Modify: `aliexpress/management/commands/reconcile_ali.py`
- Test: `aliexpress/tests.py`

**Interfaces:**
- Produces: `--execute` prints start, per-batch begin/result, and an execution summary with successful and failed counts.

- [ ] **Step 1: Write failing tests**

```python
def test_execute_reports_successful_deletion(self):
    output = StringIO()
    self.client.delete_products.return_value = True
    call_command('reconcile_ali', '--execute', stdout=output)
    self.assertIn('Deleted AliExpress cards: 1', output.getvalue())

def test_execute_reports_failed_deletion(self):
    output = StringIO()
    self.client.delete_products.return_value = False
    call_command('reconcile_ali', '--execute', stdout=output)
    self.assertIn('Delete batch 1/1 failed', output.getvalue())
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python manage.py test aliexpress.tests.ReconcileAliCommandTests -v 2`

Expected: FAIL because execution progress and deletion totals are absent.

- [ ] **Step 3: Write minimal implementation**

```python
for number, batch in enumerate(self._batches(plan['delete_ids'], 20), start=1):
    self.stdout.write(f'Delete batch {number}/{delete_batches}: {len(batch)} cards')
    if client.delete_products(batch) is True:
        deleted = AliData.objects.filter(id_ali__in=batch).delete()[0]
        self.stdout.write(f'Delete batch {number}/{delete_batches} succeeded')
    else:
        self.stdout.write(self.style.ERROR(f'Delete batch {number}/{delete_batches} failed'))
```

Log the same start/result boundaries for stock and online batches, then print a final execution summary.

- [ ] **Step 4: Run tests to verify they pass**

Run: `python manage.py test aliexpress.tests.ReconcileAliCommandTests -v 2`

Expected: PASS.

- [ ] **Step 5: Run regression tests**

Run: `python manage.py test aliexpress -v 2`

Expected: PASS.
