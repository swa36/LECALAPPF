from django.db.models import Count, F, Value
from django.db.models.functions import NullIf
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError

from catalog.models import Category, Zone
from storefront.pagination import StorefrontPagination
from storefront.serializers import (
    LinkCardSerializer,
    ProductCardSerializer,
    card_queryset_links,
    card_queryset_products,
)
from storefront.visibility import visible_links, visible_products
from vehicles.models import CarModel, Generation, Make


ORDERINGS = ("name", "price", "-price")


class ZoneFacetSerializer(serializers.Serializer):
    slug = serializers.SlugField()
    name = serializers.CharField()
    count = serializers.IntegerField()


class ProductFacetsSerializer(serializers.Serializer):
    zones = ZoneFacetSerializer(many=True)


class ProductListErrorSerializer(serializers.Serializer):
    detail = serializers.CharField()


def _car_filter(params):
    make = params.get("make")
    model = params.get("model")
    generation = params.get("generation")
    if model is not None and make is None:
        raise ValidationError({"detail": "Параметр model требует make."})
    if generation is not None and model is None:
        raise ValidationError({"detail": "Параметр generation требует model."})
    if generation is not None:
        car = get_object_or_404(Generation, slug=generation, car_model__slug=model, car_model__make__slug=make)
        return {"generation": car}
    if model is not None:
        car = get_object_or_404(CarModel, slug=model, make__slug=make)
        return {"generation__car_model": car}
    if make is not None:
        car = get_object_or_404(Make, slug=make)
        return {"generation__car_model__make": car}
    return {}


def _zone_facets(qs, relation):
    zone = f"{relation}zones"
    rows = (
        qs.filter(**{f"{zone}__isnull": False})
        .values_list(f"{zone}__slug", f"{zone}__name")
        .annotate(count=Count("pk"))
        .order_by(f"{zone}__order", f"{zone}__pk")
    )
    return [{"slug": slug, "name": name, "count": count} for slug, name, count in rows]


@extend_schema(
    parameters=[
        OpenApiParameter("category", str, description="Путь категории со всеми родительскими slug."),
        OpenApiParameter("make", str, description="Slug марки."),
        OpenApiParameter("model", str, description="Slug модели. Требует make."),
        OpenApiParameter("generation", str, description="Slug поколения. Требует model."),
        OpenApiParameter("zone", str, description="Slug зоны оклейки."),
        OpenApiParameter("ordering", str, enum=ORDERINGS, default="name"),
        OpenApiParameter("page", int, description="Номер страницы.", default=1),
        OpenApiParameter(
            StorefrontPagination.page_size_query_param,
            int,
            description=f"Размер страницы. Максимум {StorefrontPagination.max_page_size}.",
            default=StorefrontPagination.page_size,
        ),
    ],
    responses={
        200: inline_serializer("ProductList", fields={
            "count": serializers.IntegerField(),
            "page": serializers.IntegerField(),
            "pages": serializers.IntegerField(),
            "results": PolymorphicProxySerializer(
                component_name="Card",
                serializers={"product": ProductCardSerializer, "link": LinkCardSerializer},
                resource_type_field_name="kind",
                many=True,
            ),
            "facets": ProductFacetsSerializer(),
        }),
        400: ProductListErrorSerializer,
        404: ProductListErrorSerializer,
    },
)
@api_view(["GET"])
def product_list(request):
    params = request.query_params
    ordering = params.get("ordering", "name")
    if ordering not in ORDERINGS:
        raise ValidationError({"detail": "Допустимый порядок сортировки: name, price или -price."})

    car_filter = _car_filter(params)
    if car_filter:
        qs = visible_links().filter(**car_filter)
        relation, name_field = "product__", "site_name"
        card_queryset, card_serializer = card_queryset_links, LinkCardSerializer
    else:
        qs = visible_products()
        relation, name_field = "", "name"
        card_queryset, card_serializer = card_queryset_products, ProductCardSerializer

    if "category" in params:
        category = get_object_or_404(Category, slug_path=params["category"])
        qs = qs.filter(**{f"{relation}category__in": category.get_descendants(include_self=True)})

    zones = _zone_facets(qs, relation)
    if "zone" in params:
        zone_slug = params["zone"]
        # Зону без совпадений проверяем в справочнике отдельно.
        if (
            not any(zone["slug"] == zone_slug for zone in zones)
            and not Zone.objects.filter(slug=zone_slug).exists()
        ):
            raise NotFound()
        qs = qs.filter(**{f"{relation}zones__slug": zone_slug})

    sort_field = name_field
    if ordering != "name":
        price = NullIf(F(f"{relation}prices__retail_price"), Value(0))
        sort_field = price.desc(nulls_last=True) if ordering == "-price" else price.asc(nulls_last=True)
    qs = card_queryset(qs.order_by(sort_field, "pk"))
    paginator = StorefrontPagination()
    items = paginator.paginate_queryset(qs, request)
    cards = card_serializer(items, many=True).data
    facets = ProductFacetsSerializer({"zones": zones}).data
    return paginator.get_paginated_response(cards, facets=facets)
