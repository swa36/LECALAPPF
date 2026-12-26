import logging

from django.core.cache import cache
from src.lekala_class.class_marketplace.BaseMarketPlace import BaseMarketPlace
from django.conf import settings


logger = logging.getLogger(__name__)


class AvitoExchange(BaseMarketPlace):
    REDIS_TOKEN_KEY = 'avito_access_token'

    def __init__(self):
        self.client_id = settings.AVITO_ID
        self.client_secret = settings.AVITO_KEY
        super().__init__(headers={}, base_url='https://api.avito.ru')

    def get_token(self):
        token = cache.get(self.REDIS_TOKEN_KEY)
        if token:
            return token

        endpoint = '/token/'
        data = {
            'grant_type': 'client_credentials',
            'client_id': self.client_id,
            'client_secret': self.client_secret,
        }
        headers = {'Content-Type': 'application/x-www-form-urlencoded'}
        response = self._request('POST', endpoint, data=data, use_json=False, extra_headers=headers)
        token = response['access_token']

        # Avito обычно даёт токен на 1 час → TTL 50 минут
        cache.set(self.REDIS_TOKEN_KEY, token, timeout=60 * 50)
        return token

    def get_order(self, save_to_file=False):
        try:
            token = self.get_token()
            response = self._request(
                'GET',
                '/order-management/1/orders',
                params={'statuses': 'ready_to_ship'},
                extra_headers={'Authorization': f'Bearer {token}'},
            )
        except Exception:
            logger.exception('Avito orders request failed')
            return {'orders': []}

        if save_to_file:
            self._save_payload_to_file(response)
        return response or {'orders': []}

    def _get(self, endpoint, params):
        return self._request(
            'GET', endpoint, params=params, extra_headers={'Authorization': f'Bearer {self.get_token()}'},
        )

    def get_reviews(self):
        """Все отзывы о продавце. Сбой на любой странице — исключение."""
        reviews = []
        limit = 50
        while True:
            response = self._get('/ratings/v1/reviews', {'offset': len(reviews), 'limit': limit})
            if not response or 'reviews' not in response:
                raise RuntimeError('Avito reviews request failed')
            reviews += response['reviews']
            if len(response['reviews']) < limit:
                return reviews

    def get_ad_ids(self, avito_ids):
        """Номер объявления на Авито → Id из нашего фида (код 1С)."""
        ad_ids = {}
        for start in range(0, len(avito_ids), 100):
            response = self._get('/autoload/v2/items/ad_ids', {'query': ','.join(avito_ids[start:start + 100])})
            if not response or 'items' not in response:
                raise RuntimeError('Avito ad ids request failed')
            ad_ids.update({str(item['avito_id']): item['ad_id'] for item in response['items'] if item.get('ad_id')})
        return ad_ids
