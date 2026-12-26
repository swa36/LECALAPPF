import json
from datetime import time
from django.conf import settings

from catalog.models import Product
from src.lekala_class.class_marketplace.BaseMarketPlace import BaseMarketPlace
from PIL import Image
import os, requests, time, datetime
from order.models import MarketplaceControl
from wildberries.models import WBData


class WBItemCard(BaseMarketPlace):
    BASE_URL = 'https://content-api.wildberries.ru/content/'

    def __init__(self, **kwargs):
        self.headers = {
            'Authorization': settings.WB_KEY
        }
        super().__init__(self.headers, self.BASE_URL,)

    def post_items(self, data, save_to_file=False):
        endpoint = 'v2/cards/upload'
        if save_to_file:
            self._save_payload_to_file(data)
            return
        req = self._request("POST", endpoint, data)
        print(req)
        return req

    def update_item(self, data, save_to_file=False):
        endpoint = 'v2/cards/update'
        if save_to_file:
            self._save_payload_to_file(data)
            return
        req = self._request("POST", endpoint, data)
        print(req)
        return req



    def del_item(self, data=None):
        endpoint = 'v2/cards/delete/trash'
        body = {"nmIDs": data}
        return self._request("POST", endpoint, body)

    def get_items(self, param='all', cursor=None):
        parameters = {
            'all': 0,
            'withoutImg': 2,
            'withImg': 1
        }
        endpoint = 'v2/get/cards/list'
        if cursor:
            cursor_data = cursor
        else:
            cursor_data = {
                "limit": 100
            }
        data = {
            "settings": {
                "sort": {
                    "ascending": False
                },
                "filter": {
                    "textSearch": "",
                    "withPhoto": parameters[param]
                },
                "cursor": cursor_data
            }
        }
        req = self._request("POST", endpoint, data)
        return req

    def get_trash(self, cursor=None):
        """Карточки в корзине. Лежат там 30 дней, потом удаляются насовсем."""
        endpoint = 'v2/get/cards/trash'
        data = {
            "settings": {
                "sort": {"ascending": False},
                "cursor": cursor or {"limit": 100},
            }
        }
        return self._request("POST", endpoint, data)

    def set_id_wb_num(self, data):
        for i in data['cards']:
            code = i.get('vendorCode')
            try:
                prod = Product.objects.get(article_1C=code)
            except Product.DoesNotExist:
                print(f'{code}: товара с таким артикулом нет в базе')
                continue
            except Product.MultipleObjectsReturned:
                print(f'{code}: артикул задублирован в 1С — привязать нельзя')
                continue

            sizes = i.get('sizes') or []
            skus = (sizes[0].get('skus') if sizes else None) or []
            if not skus:
                print(f'{code}: у карточки нет баркода ({prod.name})')
                continue

            print(f'WB {i["imtID"]} {skus[0]} {prod.name}')
            WBData.objects.update_or_create(
                product=prod,
                defaults={
                    'offer_id': code,
                    'wb_id': i['nmID'],
                    'wb_barcode': skus[0],
                    'wb_item_id': i['imtID']
                }
            )

    def post_img(self, item):
        url = 'https://lpff.ru'
        print(f'WB {item.name} {item.wb.wb_id} {item.wb.wb_item_id} {item.wb.wb_barcode}')
        all_image = item.images.all().order_by('-main')
        family = item.category.get_family()
        video_category = family.filter(video_instruction_url__isnull=False).first()
        # photo_num = 1
        # original_width, original_height = 700, 900
        # photo_name = 0
        data_item_img = {
            "nmId": item.wb.wb_id,
            "data": []
        }
        if all_image:
            for img in all_image:
                data_item_img['data'].append(f'{url}{img.image.url}')

            if video_category:
                data_item_img['data'].append(f'{url}/{video_category.file}')
        self.post_img_link(data=json.dumps(data_item_img, ensure_ascii=False))
        time.sleep(5)
        return


    def post_img_link(self, data=None, params=None, save_to_file=False):
        endpoint = 'v3/media/save'
        print(data)
        if save_to_file:
            self._save_payload_to_file(data)
            return
        for attempt in range(5):
            req = requests.post(self.BASE_URL+endpoint, data=data, headers={
                'Content-Type':'application/json',
                'Authorization':settings.WB_KEY
            }, timeout=60)
            print(req.json())
            if req.status_code != 429:
                break
            print('Шлем повтор')
            time.sleep(10 * (attempt + 1))
        return req


class StockItemWB(BaseMarketPlace):
    BASE_URL = 'https://marketplace-api.wildberries.ru/api/'

    def __init__(self, **kwargs):
        self.headers = {
            'Authorization': settings.WB_KEY
        }
        super().__init__(self.headers, self.BASE_URL,)

    def update_remains(self, data=None, save_to_file=False):
        endpoint = 'v3/stocks/1739357'
        body = {"stocks": data}
        if save_to_file:
            return self._save_payload_to_file(body)
        req = self._request("PUT", endpoint, body)
        return req

    def del_stock_item(self, data=None):
        endpoint = 'v3/stocks/1739357'
        body = {"skus": data}
        delete = requests.delete(self.BASE_URL + endpoint, json=body)
        print(delete.text)
        return

    def work_time_wb(self):
        work_wb = MarketplaceControl.objects.get(name='wb')
        return work_wb.is_available_now()


class PriceItemWB(BaseMarketPlace):
    BASE_URL = 'https://discounts-prices-api.wildberries.ru/api/'

    def __init__(self, **kwargs):
        self.headers = {
            'Authorization': settings.WB_KEY
        }
        super().__init__(self.headers, self.BASE_URL,)

    def update_price(self, data=None, save_to_file=False):
        endpoint = 'v2/upload/task'
        body = {"data": data}
        if save_to_file:
            return self._save_payload_to_file(body)
        post = requests.post(
            url=self.BASE_URL + endpoint,
            headers=self.headers,
            json=body
        )
        print(post.json())
        return post
        # return self._make_request("POST", endpoint, params, body)

    def set_price_club_wb(self, data=None, save_to_file=False):
        endpoint = 'v2/upload/task/club-discount'
        body = {"data": data}
        if save_to_file:
            return self._save_payload_to_file(body)
        post = requests.post(
            url=self.BASE_URL + endpoint,
            headers=self.headers,
            json=body
        )
        print(post.json())
        return post


class GetOrderWB(BaseMarketPlace):
    BASE_URL = 'https://marketplace-api.wildberries.ru/api/'

    def __init__(self, **kwargs):
        self.headers = {
            'Authorization': settings.WB_KEY
        }
        super().__init__(self.headers, self.BASE_URL,)

    def get_new_order(self):
        endpoint = 'v3/orders/new'
        return self._request("GET", endpoint)


class FeedbacksWB(BaseMarketPlace):
    BASE_URL = 'https://feedbacks-api.wildberries.ru/api/v1/'
    PAGE_SIZE = 5000

    def __init__(self):
        super().__init__({'Authorization': settings.WB_KEY}, self.BASE_URL)

    def get_all(self):
        """Все отзывы продавца: и с ответом, и без. Сбой на любой странице — исключение."""
        feedbacks = []
        for is_answered in ('true', 'false'):
            skip = 0
            while True:
                response = self._request('GET', 'feedbacks', params={
                    'isAnswered': is_answered, 'take': self.PAGE_SIZE, 'skip': skip, 'order': 'dateDesc',
                })
                if not response or not response.get('data'):
                    raise RuntimeError('WB feedbacks request failed')
                page = response['data']['feedbacks'] or []
                feedbacks += page
                if len(page) < self.PAGE_SIZE:
                    break
                skip += self.PAGE_SIZE
        return feedbacks
