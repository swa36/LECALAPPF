from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

import requests
from django.core.management import call_command
from django.test import TestCase

from aliexpress.models import AliData
from aliexpress.management.commands.reconcile_ali import Command
from catalog.models import Category, Product
from src.lekala_class.class_marketplace.AliExpress import AliExpress


class AliExpressReconciliationTests(TestCase):
    @patch('src.lekala_class.class_marketplace.BaseMarketPlace.requests.request')
    def test_request_timeout_is_reported_and_returns_failure(self, request):
        request.side_effect = requests.exceptions.Timeout('timed out')
        output = StringIO()

        with redirect_stdout(output):
            self.assertFalse(AliExpress().update_stock(data=[]))

        self.assertEqual(request.call_args.kwargs['timeout'], 30)
        self.assertIn('HTTP request failed', output.getvalue())
        self.assertIn('Timeout', output.getvalue())

    @patch('src.lekala_class.class_marketplace.BaseMarketPlace.time.sleep')
    @patch('src.lekala_class.class_marketplace.BaseMarketPlace.requests.request')
    def test_update_stock_retries_rate_limit_response(self, request, sleep):
        rate_limited = requests.Response()
        rate_limited.status_code = 429
        rate_limited.url = 'https://openapi.aliexpress.ru/api/v1/product/update-sku-stock'

        successful = requests.Response()
        successful.status_code = 200
        successful._content = (
            b'{"group_id": "1", "results": [{"ok": true}]}'
        )
        successful.headers['Content-Type'] = 'application/json'
        request.side_effect = [rate_limited, successful]

        output = StringIO()
        with redirect_stdout(output):
            self.assertTrue(AliExpress().update_stock(data=[]))

        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(60.0)
        self.assertIn('HTTP 429', output.getvalue())

    @patch.object(
        AliExpress,
        '_request',
        return_value={
            'group_id': '728551676',
            'results': [
                {
                    'ok': True,
                    'task_id': '0',
                    'errors': {},
                    'external_id': '',
                },
                {
                    'ok': True,
                    'task_id': '0',
                    'errors': {},
                    'external_id': '',
                },
            ],
        },
    )
    def test_update_stock_accepts_successful_result_list(self, request):
        output = StringIO()

        with redirect_stdout(output):
            result = AliExpress().update_stock(data=[])

        self.assertTrue(result)
        self.assertNotIn(
            'AliExpress отклонил обновление остатков',
            output.getvalue(),
        )

    @patch.object(AliExpress, '_request')
    def test_update_stock_rejects_incomplete_result_list(self, request):
        client = AliExpress()
        for response in (
            {'group_id': '1', 'results': []},
            {'group_id': '1', 'results': [{'ok': True}, {'ok': False}]},
            {'group_id': '1', 'results': [{'ok': True}, {}]},
            {'group_id': '1', 'results': [{'ok': True}, 'malformed']},
            {'group_id': '1', 'results': [{'ok': 1}]},
        ):
            with self.subTest(response=response):
                request.return_value = response
                self.assertFalse(client.update_stock(data=[]))

    @patch.object(AliExpress, '_request')
    def test_update_stock_rejects_top_level_failure_with_successful_results(
        self, request
    ):
        client = AliExpress()
        for failure in (
            {'error': 'denied'},
            {'errors': {'sku': 'denied'}},
            {'code': 'denied'},
        ):
            response = {**failure, 'results': [{'ok': True}]}
            with self.subTest(response=response):
                request.return_value = response
                self.assertFalse(client.update_stock(data=[]))

    @patch.object(AliExpress, '_request')
    def test_update_stock_retries_without_sku_missing_on_ali(self, request):
        good = {'product_id': '1', 'skus': [{'sku_code': 'AA-1', 'inventory': '5'}]}
        gone = {'product_id': '2', 'skus': [{'sku_code': 'AA-2', 'inventory': '0'}]}
        request.side_effect = [
            {'data': None, 'error': {
                'code': '5', 'message': 'not found sku with code: AA-2',
            }},
            {'group_id': '1', 'results': [{'ok': True}]},
        ]
        output = StringIO()

        with redirect_stdout(output):
            self.assertTrue(AliExpress().update_stock(data=[good, gone]))

        self.assertEqual(request.call_count, 2)
        self.assertEqual(
            request.call_args_list[1].kwargs['data'], {'products': [good]}
        )
        self.assertIn('AA-2', output.getvalue())

    @patch.object(AliExpress, '_request')
    def test_update_stock_gives_up_when_missing_sku_is_not_in_batch(self, request):
        item = {'product_id': '1', 'skus': [{'sku_code': 'AA-1', 'inventory': '5'}]}
        request.return_value = {'data': None, 'error': {
            'code': '5', 'message': 'not found sku with code: AA-9',
        }}

        with redirect_stdout(StringIO()):
            self.assertFalse(AliExpress().update_stock(data=[item]))

        self.assertEqual(request.call_count, 1)

    @patch.object(AliExpress, '_request')
    def test_update_stock_skips_request_when_every_sku_is_missing(self, request):
        item = {'product_id': '1', 'skus': [{'sku_code': 'AA-1', 'inventory': '5'}]}
        request.return_value = {'data': None, 'error': {
            'code': '5', 'message': 'not found sku with code: AA-1',
        }}

        with redirect_stdout(StringIO()):
            self.assertTrue(AliExpress().update_stock(data=[item]))

        self.assertEqual(request.call_count, 1)

    @patch.object(AliExpress, '_request')
    def test_get_all_products_fails_loudly_on_broken_page(self, request):
        request.side_effect = [
            {'data': [{'id': str(index)} for index in range(50)]},
            None,
        ]

        with self.assertRaises(RuntimeError):
            AliExpress().get_all_products()

    @patch.object(AliExpress, '_request')
    def test_reads_all_ali_pages(self, request):
        request.side_effect = [{'data': [{'id': '1'}]}]

        self.assertEqual(AliExpress().get_all_products(), [{'id': '1'}])

    @patch.object(AliExpress, '_request', return_value=None)
    def test_delete_reports_api_failure(self, request):
        self.assertFalse(AliExpress().delete_products(['1']))

    @patch.object(AliExpress, '_request', return_value={'success': True})
    def test_delete_accepts_success_response_without_data(self, request):
        self.assertTrue(AliExpress().delete_products(['1']))

    @patch.object(
        AliExpress, '_request',
        return_value={'group_id': '1204027283', 'results': []},
    )
    def test_delete_accepts_group_response_with_empty_results(self, request):
        # Так Ali на деле отвечает на успешное удаление (прод, 2026-12-19).
        self.assertTrue(AliExpress().delete_products(['1']))

    @patch.object(AliExpress, '_request')
    def test_delete_rejects_group_response_with_failed_result(self, request):
        for results in ([{'ok': False}], [{'ok': True}, {}], ['malformed']):
            with self.subTest(results=results):
                request.return_value = {'group_id': '1', 'results': results}
                with redirect_stdout(StringIO()):
                    self.assertFalse(AliExpress().delete_products(['1']))

    @patch.object(AliExpress, '_request', return_value={'message': 'denied'})
    def test_delete_logs_rejected_api_response(self, request):
        output = StringIO()

        with redirect_stdout(output):
            self.assertFalse(AliExpress().delete_products(['1']))

        self.assertIn('AliExpress request rejected', output.getvalue())
        self.assertIn("'message': 'denied'", output.getvalue())

    @patch.object(AliExpress, '_request')
    def test_reads_following_ali_page_after_full_page(self, request):
        first_page = [{'id': str(index)} for index in range(50)]
        request.side_effect = [
            {'data': first_page},
            {'data': [{'id': '50'}]},
        ]

        self.assertEqual(AliExpress().get_all_products(), first_page + [{'id': '50'}])
        self.assertEqual(
            request.call_args_list[1].kwargs['data']['last_product_id'], '49'
        )

    @patch.object(AliExpress, '_request', return_value={'data': []})
    def test_delete_sends_ids_in_twenty_item_batches(self, request):
        ids = [str(index) for index in range(21)]

        self.assertTrue(AliExpress().delete_products(ids))
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args_list[0].args[:2], ('POST', '/api/v1/product/delete'))
        self.assertEqual(request.call_args_list[0].kwargs['data'], {'productIds': ids[:20]})
        self.assertEqual(request.call_args_list[1].kwargs['data'], {'productIds': ids[20:]})

    @patch.object(AliExpress, '_request', return_value={'data': []})
    def test_set_online_sends_ids_to_online_endpoint(self, request):
        self.assertTrue(AliExpress().set_online(['1']))
        self.assertEqual(request.call_args.kwargs['data'], {'productIds': ['1']})
        self.assertEqual(request.call_args.args[:2], ('POST', '/api/v1/product/online'))

    @patch.object(AliExpress, '_request', return_value={'error': 'denied'})
    def test_product_mutations_reject_error_payloads(self, request):
        client = AliExpress()

        self.assertFalse(client.delete_products(['1']))
        self.assertFalse(client.update_stock(data=[]))
        self.assertFalse(client.set_online(['1']))

    @patch.object(AliExpress, '_request')
    def test_product_mutations_require_data_in_response(self, request):
        client = AliExpress()
        for response in ({}, {'message': 'denied'}):
            with self.subTest(response=response):
                request.return_value = response
                self.assertFalse(client.delete_products(['1']))
                self.assertFalse(client.update_stock(data=[]))
                self.assertFalse(client.set_online(['1']))

    @patch.object(AliExpress, '_request')
    def test_delete_ali_forwards_params_and_returns_api_response(self, request):
        response = {'data': {'deleted': ['1']}}
        request.return_value = response

        self.assertEqual(AliExpress().delete_ali(data=['1'], params={'x': 'y'}), response)
        request.assert_called_once_with(
            'POST',
            '/api/v1/product/offline',
            data={'productIds': ['1']},
            params={'x': 'y'},
        )


class ReconcileAliCommandTests(TestCase):
    def test_stock_updates_use_one_hundred_card_batches(self):
        self.assertEqual(Command.STOCK_BATCH_SIZE, 100)

    def setUp(self):
        category = Category.objects.create(
            uuid_1C='11111111-1111-1111-1111-111111111111', name='Category'
        )
        self.product = Product.objects.create(
            uuid_1C='22222222-2222-2222-2222-222222222222',
            main_img_uuid='33333333-3333-3333-3333-333333333333',
            article_1C='ARTICLE',
            code_1C='CODE',
            data_version='v1',
            name='Product',
            description='Description',
            stock=1,
            category=category,
        )

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_dry_run_does_not_delete_stale_card(self, ali_cls):
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '100', 'sku': [{'code': 'MISSING'}]}
        ]

        call_command('reconcile_ali', stdout=StringIO())

        ali_cls.return_value.delete_products.assert_not_called()

    def _second_product(self):
        return Product.objects.create(
            uuid_1C='44444444-4444-4444-4444-444444444444',
            main_img_uuid='55555555-5555-5555-5555-555555555555',
            article_1C='ARTICLE2',
            code_1C='CODE2',
            data_version='v1',
            name='Product 2',
            description='Description',
            stock=0,
            category=self.product.category,
        )

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_execute_drops_links_to_cards_gone_from_ali(self, ali_cls):
        gone = self._second_product()
        AliData.objects.create(product=self.product, id_ali=1)
        AliData.objects.create(product=gone, id_ali=999)
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '1', 'sku': [{'code': self.product.code_1C}]}
        ]
        ali_cls.return_value.update_stock.return_value = True
        output = StringIO()

        call_command('reconcile_ali', '--execute', stdout=output)

        self.assertTrue(AliData.objects.filter(product=self.product, id_ali=1).exists())
        self.assertFalse(AliData.objects.filter(product=gone).exists())
        self.assertIn('Deleted stale local AliData links: 1', output.getvalue())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_execute_relinks_product_whose_card_has_new_id(self, ali_cls):
        AliData.objects.create(product=self.product, id_ali=999)
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '1', 'sku': [{'code': self.product.code_1C}]}
        ]
        ali_cls.return_value.update_stock.return_value = True

        call_command('reconcile_ali', '--execute', stdout=StringIO())

        self.assertEqual(AliData.objects.get(product=self.product).id_ali, 1)

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_dry_run_reports_stale_links_and_keeps_them(self, ali_cls):
        AliData.objects.create(product=self.product, id_ali=999)
        ali_cls.return_value.get_all_products.return_value = []
        output = StringIO()

        call_command('reconcile_ali', stdout=output)

        self.assertIn('stale local links: 1', output.getvalue())
        self.assertTrue(AliData.objects.filter(product=self.product).exists())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_dry_run_reports_that_no_changes_were_made(self, ali_cls):
        ali_cls.return_value.get_all_products.return_value = []
        output = StringIO()

        call_command('reconcile_ali', stdout=output)

        self.assertIn('Dry-run complete: no remote or local changes made.', output.getvalue())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_execute_keeps_linked_duplicate(self, ali_cls):
        AliData.objects.create(product=self.product, id_ali=2)
        ali_cls.return_value.get_all_products.return_value = [
            {
                'id': '1',
                'sku': [{'code': self.product.code_1C}],
                'ali_created_at': '2026-01-01',
            },
            {
                'id': '2',
                'sku': [{'code': self.product.code_1C}],
                'ali_created_at': '2026-02-01',
            },
        ]
        ali_cls.return_value.delete_products.return_value = True

        call_command('reconcile_ali', '--execute')

        ali_cls.return_value.delete_products.assert_called_once_with(['1'])

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_execute_reports_successful_deletion(self, ali_cls):
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '100', 'sku': [{'code': 'MISSING'}]}
        ]
        ali_cls.return_value.delete_products.return_value = True
        output = StringIO()

        call_command('reconcile_ali', '--execute', stdout=output)

        self.assertIn('Starting execution', output.getvalue())
        self.assertIn('Delete batch 1/1 succeeded', output.getvalue())
        self.assertIn('Deleted AliExpress cards: 1', output.getvalue())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_execute_reports_failed_deletion(self, ali_cls):
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '100', 'sku': [{'code': 'MISSING'}]}
        ]
        ali_cls.return_value.delete_products.return_value = False
        output = StringIO()

        call_command('reconcile_ali', '--execute', stdout=output)

        self.assertIn('Delete batch 1/1 failed', output.getvalue())
        self.assertIn('Failed delete batches: 1', output.getvalue())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_delete_error_payload_keeps_ali_link(self, ali_cls):
        AliData.objects.create(product=self.product, id_ali=100)
        ali_cls.return_value.get_all_products.return_value = [
            {'id': '100', 'sku': [{'code': 'MISSING'}]}
        ]
        ali_cls.return_value.delete_products.return_value = {'error': 'denied'}

        call_command('reconcile_ali', '--execute')

        self.assertTrue(AliData.objects.filter(product=self.product).exists())

    @patch('aliexpress.management.commands.reconcile_ali.AliExpress')
    def test_stock_error_payload_does_not_restore_offline_card(self, ali_cls):
        ali_cls.return_value.get_all_products.return_value = [
            {
                'id': '100',
                'sku': [{'code': self.product.code_1C}],
                'status': 'offline',
            }
        ]
        ali_cls.return_value.update_stock.return_value = {'error': 'denied'}

        call_command('reconcile_ali', '--execute')

        ali_cls.return_value.set_online.assert_not_called()
