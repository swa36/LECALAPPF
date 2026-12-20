from itertools import count
from math import isfinite

from django.conf import settings
from django.core.cache import cache
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.exceptions import APIException
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from shop.cart import cart_snapshot, get_cart
from shop.pricing import is_wholesale

from .clients import DeliveryUnavailable, apiship_request, dadata_geolocate, dadata_suggest, response_rows
from .destination import (
    COUNTRY_CHOICES, DOMESTIC, LocationSerializer, address_locations, apiship_destination, is_domestic,
    points_cache_key, points_filter,
)
from .models import DeliverySettings, allowed_providers, buyer_providers
from .tariffs import _nonnegative_int, calculate


POINTS_CACHE_TTL = 3600
POINTS_PAGE_SIZE = 1000


class DeliveryRateThrottle(SimpleRateThrottle):
    """Подсказки DaData и запросы к ApiShip: лимит по IP, чтобы чужой скрипт не выбрал суточную квоту."""

    scope = "delivery"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class SuggestQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=300)


class CityQuerySerializer(SuggestQuerySerializer):
    country = serializers.ChoiceField(choices=COUNTRY_CHOICES, default=DOMESTIC, help_text="Страна доставки.")


class AddressQuerySerializer(LocationSerializer, SuggestQuerySerializer):
    pass


class PointsQuerySerializer(LocationSerializer):
    provider = serializers.SlugField(required=False, max_length=30, help_text="Ключ службы; без него — все включённые.")


class GeolocateSerializer(LocationSerializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, attrs):
        if not (isfinite(attrs["lat"]) and isfinite(attrs["lon"])):
            raise serializers.ValidationError("Некорректные координаты.")
        return super().validate(attrs)


class CalculateSerializer(LocationSerializer):
    to_point = serializers.BooleanField()


class PickupSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    address = serializers.CharField()


class CarrierSerializer(serializers.Serializer):
    key = serializers.CharField()
    name = serializers.CharField()
    door = serializers.BooleanField(help_text="Доставка курьером до двери.")
    point = serializers.BooleanField(help_text="Доставка в пункт выдачи.")


class DeliveryOptionsSerializer(serializers.Serializer):
    delivery_enabled = serializers.BooleanField()
    carriers = CarrierSerializer(many=True, help_text="Транспортные компании из админки в порядке показа.")
    pickup = PickupSerializer(allow_null=True)
    maps_enabled = serializers.BooleanField()
    maps_key = serializers.CharField(allow_null=True, help_text="Публичный ключ Яндекс Карт (виден в странице); null — карты нет.")


class CitySerializer(serializers.Serializer):
    country = serializers.ChoiceField(choices=COUNTRY_CHOICES)
    name = serializers.CharField()
    region = serializers.CharField()
    city_guid = serializers.CharField()
    lat = serializers.FloatField(required=False)
    lon = serializers.FloatField(required=False)


class AddressSerializer(serializers.Serializer):
    value = serializers.CharField()
    lat = serializers.FloatField(required=False)
    lon = serializers.FloatField(required=False)


class PointSerializer(serializers.Serializer):
    code = serializers.CharField()
    provider = serializers.CharField()
    address = serializers.CharField()
    lat = serializers.FloatField(allow_null=True)
    lon = serializers.FloatField(allow_null=True)
    work_time = serializers.CharField()


class TariffSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    provider = serializers.CharField()
    provider_name = serializers.CharField()
    name = serializers.CharField()
    price = serializers.DecimalField(max_digits=24, decimal_places=2)
    days_min = serializers.IntegerField(allow_null=True)
    days_max = serializers.IntegerField(allow_null=True)
    to_point = serializers.BooleanField()


class DeliveryErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


class DeliveryServiceUnavailable(APIException):
    status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_detail = "Доставку сейчас не рассчитать"


FIELD_ERRORS = OpenApiResponse(response=OpenApiTypes.OBJECT, description="Ошибки по полям запроса.")
UNAVAILABLE = OpenApiResponse(response=DeliveryErrorSerializer, description=DeliveryServiceUnavailable.default_detail)


@method_decorator(never_cache, name="dispatch")
@method_decorator(vary_on_cookie, name="dispatch")
class OptionsView(APIView):
    @extend_schema(responses=DeliveryOptionsSerializer)
    def get(self, request):
        # Список ТК зависит от типа цен покупателя (розница/опт).
        carriers = [
            {"key": provider.provider_key, "name": provider.name, "door": provider.for_door, "point": provider.for_pvz}
            for provider in buyer_providers(wholesale=is_wholesale(request.user))
            if provider.for_door or provider.for_pvz
        ]
        pickup = None
        delivery_settings = DeliverySettings.load()
        if delivery_settings.pickup_enabled:
            pickup = {"enabled": True, "address": delivery_settings.pickup_address}
        return Response(DeliveryOptionsSerializer({
            # Без ApiShip список ПВЗ недоступен, но адрес можно указать вручную.
            "delivery_enabled": bool(settings.DADATA_API_TOKEN) and bool(carriers),
            "carriers": carriers,
            "pickup": pickup,
            "maps_enabled": bool(settings.YANDEX_MAPS_API_KEY),
            "maps_key": settings.YANDEX_MAPS_API_KEY or None,
        }).data)


class SuggestCitiesView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(parameters=[CityQuerySerializer], responses={
        200: CitySerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def get(self, request):
        serializer = CityQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data.get("q", "")
        country = serializer.validated_data["country"]
        if len(query) < 2:
            return Response([])
        try:
            suggestions = dadata_suggest({
                "query": query, "count": 10,
                "from_bound": {"value": "city"}, "to_bound": {"value": "settlement"},
                "locations": [{"country_iso_code": country}],
            })
        except DeliveryUnavailable as error:
            raise DeliveryServiceUnavailable from error
        cities = []
        for suggestion in suggestions:
            data = suggestion.get("data")
            if not isinstance(data, dict) or data.get("country_iso_code", country) != country:
                continue
            guid = data.get("settlement_fias_id") or data.get("city_fias_id")
            if is_domestic(country):
                name = data.get("settlement_with_type") or data.get("city_with_type") or suggestion.get("value")
                region = data.get("region_with_type") or ""
            else:
                # ApiShip ищет зарубежный город по названию — «Алматы», а не «г Алматы».
                name = data.get("settlement") or data.get("city")
                region = "" if data.get("region") == name else data.get("region_with_type") or ""
            # DaData может вернуть один город несколькими строками (разные районы) — показываем его один раз.
            if any(city["city_guid"] == guid for city in cities):
                continue
            if isinstance(guid, str) and guid and isinstance(name, str) and name:
                cities.append({
                    "country": country, "name": name, "region": region, "city_guid": guid,
                    **_dadata_coordinates(data),
                })
        return Response(CitySerializer(cities, many=True).data)


class SuggestAddressView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(parameters=[AddressQuerySerializer], responses={
        200: AddressSerializer(many=True), 400: FIELD_ERRORS,
    })
    def get(self, request):
        query = request.query_params.get("q", "").strip()
        if len(query) < 2 or not settings.DADATA_API_TOKEN:
            return Response([])
        serializer = AddressQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        try:
            suggestions = dadata_suggest({
                "query": query, "count": 10,
                "from_bound": {"value": "street"}, "to_bound": {"value": "house"},
                "locations": address_locations(serializer.validated_data),
            })
        except DeliveryUnavailable:
            # Адрес можно ввести вручную: без подсказок оформление не останавливаем.
            return Response([])
        addresses = [
            {"value": suggestion["value"], **_dadata_coordinates(suggestion.get("data"))} for suggestion in suggestions
            if isinstance(suggestion.get("value"), str) and suggestion["value"]
        ]
        return Response(AddressSerializer(addresses, many=True).data)


@method_decorator(csrf_protect, name="dispatch")
class GeolocateView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(request=GeolocateSerializer, responses={
        200: AddressSerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def post(self, request):
        serializer = GeolocateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            suggestions = dadata_geolocate(data["lat"], data["lon"])
        except DeliveryUnavailable as error:
            raise DeliveryServiceUnavailable from error

        city_guid = data["city_guid"]
        for suggestion in suggestions:
            address, location = suggestion.get("value"), suggestion.get("data")
            if not isinstance(location, dict) or not isinstance(address, str) or not address:
                continue
            guid = location.get("settlement_fias_id") or location.get("city_fias_id")
            if guid == city_guid:
                return Response(AddressSerializer([{"value": address}], many=True).data)
        return Response([])


def _coordinate(value, limit: int) -> float | None:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if -limit <= number <= limit else None


def _dadata_coordinates(data) -> dict:
    if not isinstance(data, dict):
        return {}
    lat, lon = _coordinate(data.get("geo_lat"), 90), _coordinate(data.get("geo_lon"), 180)
    return {"lat": lat, "lon": lon} if lat is not None and lon is not None else {}


def _get_points(location: dict) -> list[dict]:
    points = []
    previous_page = None
    for offset in count(0, POINTS_PAGE_SIZE):
        data = apiship_request("get", "lists/points", params={
            "filter": f"{points_filter(location)};availableOperation=[2,3]",
            "limit": POINTS_PAGE_SIZE, "offset": offset, "stateCheckOff": 0,
        })
        page = data.get("rows")
        if not isinstance(page, list) or page == previous_page:
            raise DeliveryUnavailable
        previous_page = page
        for row in response_rows(page):
            if row.get("enabled") is False or row.get("availableOperation") not in (2, 3):
                continue
            code, provider, address = row.get("code"), row.get("providerKey"), row.get("address")
            if not all(isinstance(value, str) and value for value in (code, provider, address)):
                continue
            timetable = row.get("timetable") or row.get("workTime")
            points.append({
                # id — номер пункта в ApiShip: по нему тариф берёт цену до этого пункта.
                "id": _nonnegative_int(row.get("id")),
                "code": code, "provider": provider, "address": address,
                "lat": _coordinate(row.get("lat"), 90), "lon": _coordinate(row.get("lng"), 180),
                "work_time": timetable if isinstance(timetable, str) else "",
            })
        if len(page) < POINTS_PAGE_SIZE:
            return points


class PointsView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(parameters=[PointsQuerySerializer], responses={
        200: PointSerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def get(self, request):
        serializer = PointsQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        location = serializer.validated_data
        provider = location.get("provider")
        providers = allowed_providers(to_point=True, wholesale=is_wholesale(request.user))
        if provider and provider not in providers:
            return Response([])
        if not settings.APISHIP_API_TOKEN:
            raise DeliveryServiceUnavailable
        cache_key = points_cache_key(location)
        points = cache.get(cache_key)
        if points is None:
            try:
                points = _get_points(location)
            except DeliveryUnavailable as error:
                raise DeliveryServiceUnavailable from error
            cache.set(cache_key, points, timeout=POINTS_CACHE_TTL)
        # В кэше все пункты города, покупателю — только службы, включённые в админке.
        points = [point for point in points if point["provider"] in providers and (not provider or point["provider"] == provider)]
        return Response(PointSerializer(points, many=True).data)


@method_decorator(never_cache, name="dispatch")
@method_decorator(vary_on_cookie, name="dispatch")
@method_decorator(csrf_protect, name="dispatch")
class CalculateView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(request=CalculateSerializer, responses={
        200: TariffSerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def post(self, request):
        if not settings.APISHIP_API_TOKEN:
            raise DeliveryServiceUnavailable
        serializer = CalculateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        snapshot = cart_snapshot(get_cart(request, create=False), request.user)
        item_count = sum(item["available"] for item in snapshot["items"])
        if not item_count:
            return Response({"detail": "В корзине нет товаров для заказа"}, status=status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        try:
            tariffs = calculate(
                apiship_destination(data), data["to_point"], item_count, snapshot["total"], wholesale=is_wholesale(request.user),
            )
        except DeliveryUnavailable as error:
            raise DeliveryServiceUnavailable from error
        return Response(TariffSerializer(tariffs, many=True).data)
