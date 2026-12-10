from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.utils import (
    OpenApiParameter,
    PolymorphicProxySerializer,
    extend_schema,
    extend_schema_field,
    inline_serializer,
)
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from shop.pricing import price_field
from storefront.pagination import StorefrontPagination
from storefront.search import load_search_page, normalize_query, search_items, search_vehicles
from storefront.card_media import card_media
from storefront.serializers import CrumbSerializer, LinkCardSerializer, ProductCardSerializer
from storefront.views_products import ProductListErrorSerializer
from vehicles.models import Applicability


class VehicleSuggestionSerializer(CrumbSerializer):
    kind = serializers.SerializerMethodField()
    title = serializers.CharField()

    # Вложенный enum сохраняет прежние имена enum-компонентов карточек.
    @extend_schema_field({"type": "string", "allOf": [{"enum": ["make", "model"]}]})
    def get_kind(self, suggestion):
        return suggestion["kind"]


@vary_on_cookie
@extend_schema(
    parameters=[
        OpenApiParameter("q", str, description="Поисковый запрос."),
        OpenApiParameter("page", int, description="Номер страницы.", default=1),
        OpenApiParameter(
            StorefrontPagination.page_size_query_param,
            int,
            description=f"Размер страницы. Максимум {StorefrontPagination.max_page_size}.",
            default=StorefrontPagination.page_size,
        ),
    ],
    responses={
        200: inline_serializer("SearchResults", fields={
            "count": serializers.IntegerField(),
            "page": serializers.IntegerField(),
            "pages": serializers.IntegerField(),
            "results": PolymorphicProxySerializer(
                component_name="Card",
                serializers={"product": ProductCardSerializer, "link": LinkCardSerializer},
                resource_type_field_name="kind",
                many=True,
            ),
            "query": serializers.CharField(allow_blank=True),
            "vehicles": VehicleSuggestionSerializer(many=True),
        }),
        404: ProductListErrorSerializer,
    },
)
@api_view(["GET"])
def search(request):
    query = request.query_params.get("q", "")[:200]
    words = normalize_query(query)
    if not words:
        return Response({"count": 0, "page": 1, "pages": 1, "results": [], "query": query, "vehicles": []})

    paginator = StorefrontPagination()
    page = paginator.paginate_queryset(search_items(words, query=query), request)
    items = load_search_page(page)
    products = [item.product if isinstance(item, Applicability) else item for item in items]
    context = {"price_field": price_field(request.user), "card_media": card_media(products)}
    cards = []
    for item in items:
        serializer = LinkCardSerializer if isinstance(item, Applicability) else ProductCardSerializer
        cards.append(serializer(item, context=context).data)
    vehicles = VehicleSuggestionSerializer(search_vehicles(words), many=True).data
    return paginator.get_paginated_response(cards, query=query, vehicles=vehicles)
