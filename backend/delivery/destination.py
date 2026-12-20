"""Город доставки: Россия — по ФИАС-коду, Казахстан и Беларусь — по названию.

DaData отдаёт ФИАС-код только для российских городов; для КЗ и РБ вместо него приходит
идентификатор OpenStreetMap (``relation:2465058``). ApiShip у зарубежных городов ФИАС
не знает и считает тарифы и ищет пункты по стране и названию города.
"""

import hashlib
import re

from rest_framework import serializers


DOMESTIC = "RU"
COUNTRIES = {"RU": "Россия", "KZ": "Казахстан", "BY": "Беларусь"}
COUNTRY_CHOICES = list(COUNTRIES.items())

# ФИАС-код города из DaData — UUID; произвольные строки не доходят до ApiShip и не засоряют кэш.
FIAS_PATTERN = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
OSM_PATTERN = r"(?:relation|node|way):[0-9]{1,20}"
CITY_GUID_PATTERN = rf"^(?:{FIAS_PATTERN}|{OSM_PATTERN})$"
# Название уходит в фильтр ApiShip («city=…;…»): без «;», «=», скобок фильтра и кавычек.
CITY_NAME = re.compile(r"[^\W\d_](?:[\w .’'()-]{0,98}[\w.)])?")


def is_domestic(country: str) -> bool:
    return country == DOMESTIC


def country_name(country: str) -> str:
    return COUNTRIES.get(country, country)


def apiship_destination(location: dict) -> dict:
    """Получатель для калькулятора ApiShip."""
    if is_domestic(location["country"]):
        return {"countryCode": DOMESTIC, "cityGuid": location["city_guid"]}
    return {"countryCode": location["country"], "city": location["city"]}


def points_filter(location: dict) -> str:
    if is_domestic(location["country"]):
        return f"cityGuid={location['city_guid']}"
    return f"countryCode={location['country']};city={location['city']}"


def points_cache_key(location: dict) -> str:
    if is_domestic(location["country"]):
        return f"delivery:points:{location['city_guid']}"
    digest = hashlib.sha256(location["city"].casefold().encode()).hexdigest()[:32]
    return f"delivery:points:{location['country']}:{digest}"


def address_locations(location: dict) -> list[dict]:
    """Ограничение подсказок DaData выбранным городом."""
    if is_domestic(location["country"]):
        return [{"city_fias_id": location["city_guid"]}, {"settlement_fias_id": location["city_guid"]}]
    country, city = location["country"], location["city"]
    return [{"country_iso_code": country, "city": city}, {"country_iso_code": country, "settlement": city}]


class LocationSerializer(serializers.Serializer):
    """Город доставки в запросах витрины. Без страны — Россия, как до появления КЗ и РБ."""

    country = serializers.ChoiceField(choices=COUNTRY_CHOICES, default=DOMESTIC, help_text="Страна доставки.")
    city_guid = serializers.RegexField(
        CITY_GUID_PATTERN, max_length=64, error_messages={"invalid": "Некорректный идентификатор города."},
        help_text="ФИАС-код города для России, идентификатор DaData для Казахстана и Беларуси.",
    )
    city = serializers.CharField(
        required=False, max_length=255, help_text="Название города; для Казахстана и Беларуси обязательно.",
    )

    def validate(self, attrs):
        attrs = super().validate(attrs)
        country = attrs.get("country", DOMESTIC)
        attrs["country"] = country
        attrs["city_guid"] = attrs["city_guid"].lower()
        if is_domestic(country):
            if not re.fullmatch(FIAS_PATTERN, attrs["city_guid"]):
                raise serializers.ValidationError({"city_guid": "Некорректный идентификатор города."})
        else:
            city = " ".join(attrs.get("city", "").split())
            if not CITY_NAME.fullmatch(city):
                raise serializers.ValidationError({"city": "Укажите город из подсказок."})
            attrs["city"] = city
        return attrs
