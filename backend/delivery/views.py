from itertools import count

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

from .clients import DeliveryUnavailable, apiship_request, dadata_suggest, response_rows
from .models import DeliverySettings, allowed_providers
from .tariffs import calculate


POINTS_CACHE_TTL = 3600
POINTS_PAGE_SIZE = 1000
# ФИАС-код города из DaData — UUID; произвольные строки не доходят до ApiShip и не засоряют кэш.
CITY_GUID_PATTERN = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"


class DeliveryRateThrottle(SimpleRateThrottle):
    """Подсказки DaData и запросы к ApiShip: лимит по IP, чтобы чужой скрипт не выбрал суточную квоту."""

    scope = "delivery"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class CityGuidSerializer(serializers.Serializer):
    city_guid = serializers.RegexField(
        CITY_GUID_PATTERN, max_length=64, error_messages={"invalid": "Некорректный идентификатор города."},
    )


class SuggestQuerySerializer(serializers.Serializer):
    q = serializers.CharField(required=False, allow_blank=True, max_length=300)


class AddressQuerySerializer(CityGuidSerializer, SuggestQuerySerializer):
    pass


class CalculateSerializer(CityGuidSerializer):
    to_point = serializers.BooleanField()


class PickupSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    address = serializers.CharField()


class DeliveryOptionsSerializer(serializers.Serializer):
    delivery_enabled = serializers.BooleanField()
    pickup = PickupSerializer(allow_null=True)
    maps_enabled = serializers.BooleanField()
    maps_key = serializers.CharField(allow_null=True, help_text="Публичный ключ Яндекс Карт (виден в странице); null — карты нет.")


class CitySerializer(serializers.Serializer):
    name = serializers.CharField()
    region = serializers.CharField()
    city_guid = serializers.CharField()


class AddressSerializer(serializers.Serializer):
    value = serializers.CharField()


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


class OptionsView(APIView):
    @extend_schema(responses=DeliveryOptionsSerializer)
    def get(self, request):
        pickup = None
        delivery_settings = DeliverySettings.load()
        if delivery_settings.pickup_enabled:
            pickup = {"enabled": True, "address": delivery_settings.pickup_address}
        return Response(DeliveryOptionsSerializer({
            # Без DaData покупатель не выберет город, без ApiShip — тариф: доставка только с обоими ключами.
            "delivery_enabled": bool(settings.APISHIP_API_TOKEN and settings.DADATA_API_TOKEN),
            "pickup": pickup,
            "maps_enabled": bool(settings.YANDEX_MAPS_API_KEY),
            "maps_key": settings.YANDEX_MAPS_API_KEY or None,
        }).data)


class SuggestCitiesView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(parameters=[SuggestQuerySerializer], responses={
        200: CitySerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def get(self, request):
        serializer = SuggestQuerySerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        query = serializer.validated_data.get("q", "")
        if len(query) < 2:
            return Response([])
        try:
            suggestions = dadata_suggest({
                "query": query, "count": 10,
                "from_bound": {"value": "city"}, "to_bound": {"value": "settlement"},
                "locations": [{"country_iso_code": "RU"}],
            })
        except DeliveryUnavailable as error:
            raise DeliveryServiceUnavailable from error
        cities = []
        for suggestion in suggestions:
            data = suggestion.get("data")
            if not isinstance(data, dict):
                continue
            guid = data.get("settlement_fias_id") or data.get("city_fias_id")
            name = data.get("settlement_with_type") or data.get("city_with_type") or suggestion.get("value")
            if guid and name:
                cities.append({"name": name, "region": data.get("region_with_type") or "", "city_guid": guid})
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
        city_guid = serializer.validated_data["city_guid"]
        try:
            suggestions = dadata_suggest({
                "query": query, "count": 10,
                "from_bound": {"value": "street"}, "to_bound": {"value": "house"},
                "locations": [{"city_fias_id": city_guid}, {"settlement_fias_id": city_guid}],
            })
        except DeliveryUnavailable:
            # Адрес можно ввести вручную: без подсказок оформление не останавливаем.
            return Response([])
        addresses = [
            {"value": suggestion["value"]} for suggestion in suggestions
            if isinstance(suggestion.get("value"), str) and suggestion["value"]
        ]
        return Response(AddressSerializer(addresses, many=True).data)


def _coordinate(value, limit: int) -> float | None:
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return number if -limit <= number <= limit else None


def _get_points(city_guid: str) -> list[dict]:
    points = []
    previous_page = None
    for offset in count(0, POINTS_PAGE_SIZE):
        data = apiship_request("get", "lists/points", params={
            "filter": f"cityGuid={city_guid};availableOperation=[2,3]",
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
                "code": code, "provider": provider, "address": address,
                "lat": _coordinate(row.get("lat"), 90), "lon": _coordinate(row.get("lng"), 180),
                "work_time": timetable if isinstance(timetable, str) else "",
            })
        if len(page) < POINTS_PAGE_SIZE:
            return points


class PointsView(APIView):
    throttle_classes = [DeliveryRateThrottle]

    @extend_schema(parameters=[CityGuidSerializer], responses={
        200: PointSerializer(many=True), 400: FIELD_ERRORS, 503: UNAVAILABLE,
    })
    def get(self, request):
        serializer = CityGuidSerializer(data=request.query_params)
        serializer.is_valid(raise_exception=True)
        city_guid = serializer.validated_data["city_guid"].lower()
        if not settings.APISHIP_API_TOKEN:
            raise DeliveryServiceUnavailable
        cache_key = f"delivery:points:{city_guid}"
        points = cache.get(cache_key)
        if points is None:
            try:
                points = _get_points(city_guid)
            except DeliveryUnavailable as error:
                raise DeliveryServiceUnavailable from error
            cache.set(cache_key, points, timeout=POINTS_CACHE_TTL)
        # В кэше все пункты города, покупателю — только службы, включённые в админке.
        providers = allowed_providers(to_point=True, wholesale=is_wholesale(request.user))
        points = [point for point in points if point["provider"] in providers]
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
                data["city_guid"], data["to_point"], item_count, snapshot["total"], wholesale=is_wholesale(request.user),
            )
        except DeliveryUnavailable as error:
            raise DeliveryServiceUnavailable from error
        return Response(TariffSerializer(tariffs, many=True).data)
