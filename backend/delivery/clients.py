"""Запросы к ApiShip и DaData с серверными токенами."""

import logging
from decimal import Decimal

import requests
from django.conf import settings
from django.core.cache import cache


logger = logging.getLogger(__name__)
HTTP_TIMEOUT = 10
DADATA_ADDRESS_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest/address"
DADATA_GEOLOCATE_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/geolocate/address"


class DeliveryUnavailable(Exception):
    """ApiShip недоступен или вернул ответ, который нельзя использовать."""


APISHIP_DOWN_CACHE_KEY = "delivery:apiship-down"
# Сколько секунд после сбоя ApiShip не дёргаем: покупатель сразу видит ввод адреса и карту, а не ждёт таймаут.
APISHIP_DOWN_TTL = 60


def apiship_request(method: str, path: str, **kwargs) -> dict:
    if not settings.APISHIP_API_TOKEN or cache.get(APISHIP_DOWN_CACHE_KEY):
        raise DeliveryUnavailable
    url = f"{settings.APISHIP_BASE_URL.rstrip('/')}/{path}"
    try:
        response = requests.request(
            method, url, headers={"Accept": "application/json", "Authorization": settings.APISHIP_API_TOKEN},
            timeout=HTTP_TIMEOUT, allow_redirects=False, **kwargs,
        )
        if response.status_code >= 500:
            cache.set(APISHIP_DOWN_CACHE_KEY, True, timeout=APISHIP_DOWN_TTL)
        response.raise_for_status()
        if not 200 <= response.status_code < 300:
            raise DeliveryUnavailable
        data = response.json(parse_float=Decimal)
    except (requests.RequestException, ValueError) as error:
        if isinstance(error, (requests.Timeout, requests.ConnectionError)):
            # ApiShip не отвечает: 4xx (неверный запрос) сюда не относится и остальных покупателей не задевает.
            cache.set(APISHIP_DOWN_CACHE_KEY, True, timeout=APISHIP_DOWN_TTL)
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
    return _dadata_addresses(DADATA_ADDRESS_URL, body)


def dadata_geolocate(lat: float, lon: float) -> list[dict]:
    return _dadata_addresses(DADATA_GEOLOCATE_URL, {"lat": lat, "lon": lon, "count": 10, "radius_meters": 120})


def _dadata_addresses(url: str, body: dict) -> list[dict]:
    if not settings.DADATA_API_TOKEN:
        raise DeliveryUnavailable("Не задан ключ DaData")
    try:
        response = requests.post(
            url, json=body,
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


APISHIP_PROVIDERS_CACHE_KEY = "delivery:apiship-providers"
APISHIP_PROVIDERS_CACHE_TTL = 3600


def apiship_providers() -> dict[str, str]:
    """Службы, подключённые в кабинете ApiShip: ключ → название. Только их можно добавить в админке."""
    cached = cache.get(APISHIP_PROVIDERS_CACHE_KEY)
    if cached is not None:
        return cached
    connected = []
    for row in response_rows(apiship_request("get", "connections", params={"limit": 100}).get("rows")):
        key = row.get("providerKey")
        if isinstance(key, str) and key and not row.get("archive") and key not in connected:
            connected.append(key)
    names = {
        row["key"]: row["name"]
        for row in response_rows(apiship_request("get", "lists/providers", params={"limit": 500}).get("rows"))
        if isinstance(row.get("key"), str) and isinstance(row.get("name"), str) and row["name"]
    }
    providers = {key: names.get(key, key) for key in connected}
    cache.set(APISHIP_PROVIDERS_CACHE_KEY, providers, timeout=APISHIP_PROVIDERS_CACHE_TTL)
    return providers
