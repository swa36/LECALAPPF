from aliexpress.models import AliData
from src.lekala_class.class_marketplace.BaseMarketPlace import BaseMarketPlace
from django.conf import settings
from catalog.models import Product
import requests


class AliExpress(BaseMarketPlace):
    BASE_URL = 'https://openapi.aliexpress.ru/'

    def __init__(self):
        self.headers = {
            'x-auth-token': settings.ALI_KEY,
            'Content-Type': 'application/json',
        }
        super().__init__(headers=self.headers, base_url=self.BASE_URL)

    def get_item(self, params=None, data=None, save_to_file=False):
        endpoint = 'api/v1/scroll-short-product-by-filter'
        body = {
            "filter": {
                "search_content": {
                    "content_values": data,
                    "content_type": "SKU_SELLER_SKU"
                }
            },
            "limit": 50
        }
        if save_to_file:
            self._save_payload_to_file(body)
            return body
        return self._request("POST", endpoint, data=body, params=params)

    MISSING_SKU_PREFIX = 'not found sku with code:'

    def update_stock(self, params=None, data=None, save_to_file=False):
        endpoint = 'api/v1/product/update-sku-stock'
        body = {"products": data}
        if save_to_file:
            self._save_payload_to_file(body)
            return body
        products = list(data or [])
        while True:
            response = self._request(
                "POST", endpoint, data={"products": products}, params=params
            )
            if self._is_stock_update_success_response(response):
                return True
            # Ali отклоняет всю пачку из-за одного артикула, карточки которого
            # у него больше нет. Убираем этот артикул и шлём пачку заново.
            missing = self._missing_sku_code(response)
            remaining = [
                item for item in products
                if missing is None
                or all(sku.get('sku_code') != missing for sku in item.get('skus', []))
            ]
            if missing is None or len(remaining) == len(products):
                print(f'AliExpress отклонил обновление остатков: {response!r}')
                return False
            print(f'AliExpress: карточки с артикулом {missing} нет, пропущен')
            products = remaining
            if not products:
                return True

    @classmethod
    def _missing_sku_code(cls, response):
        if not isinstance(response, dict):
            return None
        error = response.get('error')
        if not isinstance(error, dict):
            return None
        message = str(error.get('message') or '')
        if not message.startswith(cls.MISSING_SKU_PREFIX):
            return None
        return message[len(cls.MISSING_SKU_PREFIX):].strip() or None

    def get_data_order(self, params=None, save_to_file=False):
        endpoint = 'seller-api/v1/order/get-order-list'
        body = {
            "order_statuses": [],
            "page_size": 50,
            "page": 1
        }
        if save_to_file:
            self._save_payload_to_file(body)
            return body
        return self._request("POST", endpoint, data=body, params=params)

    def get_order(self, params=None, save_to_file=False):
        endpoint = 'seller-api/v1/order/get-order-list'
        body = {
            "order_statuses": ["Created"],
            "page_size": 5,
            "page": 1
        }
        if save_to_file:
            self._save_payload_to_file(body)
            return
        return self._request("POST", endpoint, data=body, params=params)

    def get_all_products(self) -> list[dict]:
        result, last_product_id = [], None
        while True:
            body = {'limit': 50, 'filter': {}}
            if last_product_id:
                body['last_product_id'] = last_product_id
            response = self._request(
                'POST', 'api/v1/scroll-short-product-by-filter', data=body
            )
            # Неполный список карточек опасен: по нему reconcile_ali удаляет
            # связки, поэтому сбой страницы — это ошибка, а не конец списка.
            if not isinstance(response, dict) or not isinstance(response.get('data'), list):
                raise RuntimeError(
                    f'AliExpress: не удалось прочитать список карточек: {response!r}'
                )
            page = response['data']
            result.extend(page)
            if len(page) < 50:
                return result
            last_product_id = page[-1]['id']

    def _execute_product_batches(self, endpoint: str, ids: list[str]) -> bool:
        for start in range(0, len(ids), 20):
            response = self._request(
                'POST', endpoint, data={'productIds': ids[start:start + 20]}
            )
            if not self._is_success_response(response):
                print(
                    f'AliExpress request rejected for {endpoint}: '
                    f'{response!r}'
                )
                return False
        return True

    @staticmethod
    def _is_success_response(response) -> bool:
        if not isinstance(response, dict):
            return False
        if any(key in response for key in ('error', 'errors', 'code')):
            return False
        if 'data' in response or response.get('success') is True:
            return True
        # Удаление Ali подтверждает так: {'group_id': ..., 'results': []};
        # пустой список — успех, а записи в нём должны быть все с ok=True.
        results = response.get('results')
        if 'group_id' in response and isinstance(results, list):
            return all(
                isinstance(item, dict) and item.get('ok') is True
                for item in results
            )
        result = response.get('result')
        return result is True or (
            isinstance(result, dict) and result.get('success') is True
        )

    @staticmethod
    def _is_stock_update_success_response(response) -> bool:
        if not isinstance(response, dict):
            return False
        if any(key in response for key in ('error', 'errors', 'code')):
            return False
        results = response.get('results')
        return (
            isinstance(results, list)
            and bool(results)
            and all(
                isinstance(result, dict) and result.get('ok') is True
                for result in results
            )
        )

    def delete_products(self, ids: list[str]) -> bool:
        return self._execute_product_batches('/api/v1/product/delete', ids)

    def set_online(self, ids: list[str]) -> bool:
        return self._execute_product_batches('/api/v1/product/online', ids)

    def delete_ali(self, params=None, data=None, save_to_file=False):
        endpoint = '/api/v1/product/offline'
        body = {"productIds": data}
        if save_to_file:
            self._save_payload_to_file(body)
            return body
        return self._request("POST", endpoint, data=body, params=params)

    def set_id_ali(self, article, id_ali):
        try:
            product = Product.objects.get(code_1C=article)
            AliData.objects.update_or_create(product=product, id_ali=id_ali)
        except Exception as ex:
            print(f'❌ Ошибка для артикула {article}: {ex}')
            return id_ali
