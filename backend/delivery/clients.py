"""Запросы к ApiShip и DaData с серверными токенами."""

import logging
from decimal import Decimal

import requests
from django.conf import settings


logger = logging.getLogger(__name__)
HTTP_TIMEOUT = 10
DADATA_ADDRESS_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/address"


class DeliveryUnavailable(Exception):
    """ApiShip недоступен или вернул ответ, который нельзя использовать."""


def apiship_request(method: str, path: str, **kwargs) -> dict:
    if not settings.APISHIP_API_TOKEN:
        raise DeliveryUnavailable
    url = f"{settings.APISHIP_BASE_URL.rstrip('/')}/{path}"
    try:
        response = requests.request(
            method, url, headers={"Accept": "application/json", "Authorization": settings.APISHIP_API_TOKEN},
            timeout=HTTP_TIMEOUT, allow_redirects=False, **kwargs,
        )
        response.raise_for_status()
        if not 200 <= response.status_code < 300:
            raise DeliveryUnavailable
        data = response.json(parse_float=Decimal)
    except (requests.RequestException, ValueError) as error:
        logger.warning("Сбой ApiShip (%s): %s", path, type(error).__name__)
        raise DeliveryUnavailable from error
    if not isinstance(data, dict):
        logger.warning("ApiShip вернул ответ неожиданного формата (%s)", path)
        raise DeliveryUnavailable
    return data


def response_rows(value) -> list[dict]:
    if not isinstance(value, list):
        return []
    return [row for row in value if isinstance(row, dict)]


def dadata_suggest(body: dict) -> list[dict]:
    """Подсказки DaData. Нет ключа или сбой — DeliveryUnavailable: без города доставку не выбрать."""
    if not settings.DADATA_API_TOKEN:
        raise DeliveryUnavailable("Не задан ключ DaData")
    try:
        response = requests.post(
            DADATA_ADDRESS_URL, json=body,
            headers={"Accept": "application/json", "Authorization": f"Token {settings.DADATA_API_TOKEN}"},
            timeout=HTTP_TIMEOUT, allow_redirects=False,
        )
        response.raise_for_status()
        if not 200 <= response.status_code < 300:
            raise DeliveryUnavailable(f"DaData ответила {response.status_code}")
        data = response.json()
    except (requests.RequestException, ValueError) as error:
        logger.warning("Сбой подсказок DaData: %s", type(error).__name__)
        raise DeliveryUnavailable("Сбой подсказок DaData") from error
    return response_rows(data.get("suggestions")) if isinstance(data, dict) else []
