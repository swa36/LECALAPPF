import re

from django.db.models import Count, F, Q, Value
from django.db.models.functions import Coalesce, NullIf
from django.shortcuts import get_object_or_404
from django.views.decorators.vary import vary_on_cookie
from drf_spectacular.utils import OpenApiParameter, PolymorphicProxySerializer, extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.response import Response

from catalog.models import Category, Product, Zone
from pages.models import SiteSettings
from shop.pricing import price_field
from storefront.pagination import StorefrontPagination
from storefront.analytics import analytics_category
from storefront.canonical import canonical_link
from storefront.paths import category_path, generation_path, link_path, make_path, model_path, product_path
from storefront.seo_text import truncate_words
from storefront.serializers import (
    LinkCardSerializer,
    LinkDetailNotFoundSerializer,
    LinkDetailSerializer,
    ProductCardSerializer,
    ProductDetailErrorSerializer,
    ProductDetailSerializer,
    card_queryset_links,
    card_queryset_products,
    generation_title,
    vehicle_title,
)
from storefront.card_media import card_media
from storefront.documents import category_documents
from storefront.og_image import og_image_url
from storefront.video import product_videos
from storefront.visibility import is_visible, visible_links, visible_products
from vehicles.models import Applicability, CarModel, Generation, Make


ORDERINGS = ("name", "price", "-price", "new")


def prepare_fitments(products):
    # Один запрос на страницу, без загрузки фотографий и описаний связок.
    choices = {}
    rows = Applicability.objects.filter(product__in=products).values_list(
        "product_id", "generation__car_model__make__slug", "generation__car_model__slug",
        "generation__slug", "product__slug", "generation__car_model__make__name",
        "generation__car_model__name", "generation__name", "generation__years",
    ).order_by("generation__car_model__make__name", "generation__car_model__name", "-generation__year_from", "pk")
    for pk, make, model, generation, slug, brand, car, variant, years in rows:
        choices.setdefault(pk, []).append({
            "path": f"/cars/{make}/{model}/{generation}/{slug}/",
            "title": " ".join(filter(None, (brand, car, variant, years))),
        })
    for product in products:
        options = choices.get(product.pk, [])
        if len(options) == 1:
            product.single_fitment_path = options[0]["path"]
        elif options:
            product.fitments = options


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


@vary_on_cookie
@extend_schema(
    parameters=[
        OpenApiParameter("category", str, description="Путь категории со всеми родительскими slug."),
        OpenApiParameter("make", str, description="Slug марки."),
        OpenApiParameter("model", str, description="Slug модели. Требует make."),
        OpenApiParameter("generation", str, description="Slug поколения. Требует model."),
        OpenApiParameter("zone", str, description="Slug зоны оклейки."),
        OpenApiParameter("ordering", str, enum=ORDERINGS, default="name"),
        OpenApiParameter("with_price", int, enum=[1], description="1 — только товары с ценой, без «Цена по запросу»."),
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
        raise ValidationError({"detail": "Допустимый порядок сортировки: name, price, -price или new."})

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

    field = price_field(request.user)
    if params.get("with_price") == "1":
        has_price = Q(**{f"{relation}prices__retail_price__gt": 0}) | Q(**{f"{relation}prices__{field}__gt": 0})
        qs = qs.filter(has_price)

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

    if ordering == "new":
        sort_fields = (F(f"{relation}created_at").desc(nulls_last=True), "-pk")
    elif ordering in ("price", "-price"):
        retail_price = NullIf(F(f"{relation}prices__retail_price"), Value(0))
        price = retail_price
        if field != "retail_price":
            price = Coalesce(NullIf(F(f"{relation}prices__{field}"), Value(0)), retail_price)
        sort_field = price.desc(nulls_last=True) if ordering == "-price" else price.asc(nulls_last=True)
        sort_fields = (sort_field, "pk")
    else:
        sort_fields = (name_field, "pk")
    qs = card_queryset(qs.order_by(*sort_fields))
    paginator = StorefrontPagination()
    items = paginator.paginate_queryset(qs, request)
    products = [item.product for item in items] if card_serializer is LinkCardSerializer else items
    context = {"price_field": field, "card_media": card_media(products)}
    if not car_filter:
        prepare_fitments(products)
    cards = card_serializer(items, many=True, context=context).data
    facets = ProductFacetsSerializer({"zones": zones}).data
    return paginator.get_paginated_response(cards, facets=facets)


class ProductGone(APIException):
    status_code = status.HTTP_410_GONE
    default_detail = "Товар снят с продажи"


def _detail_product(slug):
    product = get_object_or_404(Product.objects.select_related("category", "prices"), slug=slug)
    if not is_visible(product):
        raise ProductGone()
    return product


def _product_links(product):
    return product.applicability.select_related("generation__car_model__make").order_by(
        "generation__car_model__make__name", "generation__car_model__name", "-generation__year_from", "pk",
    )


def _attributes_and_videos(product, categories):
    rows = (
        product.additional_attributes
        .filter(Q(attribute_name__show_on_site=True) | Q(attribute_name__name_attribute="URL"))
        .order_by("pk")
        .values_list("attribute_name__name_attribute", "attribute_name__show_on_site", "value_attribute")
    )
    attributes = []
    urls = []
    for name, show, value in rows:
        value = value.strip()
        if not value:
            continue
        if show:
            attributes.append({"name": name, "value": value})
        if name == "URL":
            urls.append(value)
    return attributes, product_videos(urls, categories)


_LEAD_FILLER = frozenset({"автомобиля", "автомобиле", "автомобилей", "для", "на", "оклейки", "защиты"})
_WORD_RE = re.compile(r"[a-zа-яё0-9]+")


def _significant_words(value: str) -> set[str]:
    return {
        word.replace("ё", "е")
        for word in _WORD_RE.findall(value.casefold())
        if word.replace("ё", "е") not in _LEAD_FILLER
    }


def _strip_redundant_lead(base: str, text: str) -> str:
    """Убирает первую строку/предложение описания, если оно дублирует название товара."""
    match = re.match(r"^([^\n.!?]+[.!?]?)(?:\s*\n+\s*|\s+)(.+)$", text, flags=re.S)
    if not match:
        return text
    lead, rest = match.group(1).strip(), match.group(2).strip()
    if not rest or len(lead) > len(base) + 40:
        return text
    base_words = _significant_words(base)
    if len(base_words) >= 3 and base_words <= _significant_words(lead):
        return rest
    return text


def page_name_and_description(product, links, link=None):
    """Название и описание страницы товара или связки (их же берут товарные фиды).

    links — все связки товара с select_related("generation__car_model__make").
    """
    base = name = product.name if link is None else link.site_name
    if link and any(other.pk != link.pk and other.site_name == name for other in links):
        # Один комплект может подходить сразу нескольким рестайлингам.
        generation = link.generation
        variant = generation_title(generation)
        if any(other.generation.car_model_id != generation.car_model_id and other.site_name == name for other in links):
            variant = vehicle_title(generation)
        name = f"{name} — {variant}"
    # Текст из 1С общий у вариантов комплекта и у машин: различие — в названии, поэтому описание начинаем с него.
    text = product.description.strip()
    if not text:
        description = name
    elif text[:len(base)].casefold() != base.casefold():
        body = _strip_redundant_lead(base, text)
        description = f"{name}. {body}"
    else:
        description = text if name == base else name + text[len(base):]
    return name, description


def _detail_response(request, product, links, link=None):
    category = product.category
    section_path = category_path(category) if category is not None else None
    images = []
    link_images = []
    vehicle = None
    ancestors = list(category.get_ancestors(include_self=True)) if category is not None else []
    if link is None:
        name, path = product.name, product_path(product)
        canonical = path
        breadcrumbs = [
            {"name": ancestor.name, "path": category_path(ancestor)}
            for ancestor in ancestors
            if ancestor.slug_path
        ]
        serializer = ProductDetailSerializer
    else:
        name, path = link.site_name, link_path(link)
        canonical = link_path(canonical_link(link, links))
        generation = link.generation
        model = generation.car_model
        make = model.make
        generation_crumb = {"name": generation_title(generation), "path": generation_path(generation)}
        vehicle = {
            "make": {"name": make.name, "path": make_path(make)},
            "model": {"name": model.name, "path": model_path(model)},
            "generation": {"title": generation_crumb["name"], "path": generation_crumb["path"]},
        }
        breadcrumbs = [vehicle["make"], vehicle["model"], generation_crumb]
        link_images = list(link.images.exclude(image="").order_by("order", "pk"))
        images = list(link_images)
        serializer = LinkDetailSerializer

    name, description = page_name_and_description(product, links, link)

    product_images = list(product.images.exclude(image="").order_by("-main", "pk"))
    images.extend(product_images)
    # Превью: главное фото связки → остальные её фото → главное фото товара → остальные. Битое фото пропускаем.
    og_sources = sorted(link_images, key=lambda image: not image.is_main) + product_images
    attributes, videos = _attributes_and_videos(product, ancestors)
    data = {
        "product": product,
        "slug": product.slug,
        "path": path,
        "name": name,
        "article": product.article_1C,
        "description": product.description,
        "production_time": SiteSettings.load().production_time,
        "images": [{"url": image.image.url, "alt": name} for image in images],
        "category": {"name": category.name, "path": section_path} if section_path else None,
        "breadcrumbs": breadcrumbs,
        "analytics_category": analytics_category(ancestors),
        "zones": product.zones.order_by("order", "pk"),
        "attributes": attributes,
        "videos": videos,
        "documents": category_documents(ancestors),
        "vehicles": [
            {"title": vehicle_title(fitment.generation), "path": generation_path(fitment.generation)}
            for fitment in links
        ],
        "reviews": product.reviews.shown().with_photos(),
        "vehicle": vehicle,
        "seo": {
            "title": name,
            "description": truncate_words(" ".join(description.split()), 160),
            "canonical": canonical,
            "noindex": link is None and bool(links),
            "image": next(filter(None, (og_image_url(image.image) for image in og_sources)), None),
        },
    }
    return Response(serializer(data, context={"price_field": price_field(request.user)}).data)


@vary_on_cookie
@extend_schema(
    operation_id="products_detail_retrieve",
    responses={200: ProductDetailSerializer, 404: ProductDetailErrorSerializer, 410: ProductDetailErrorSerializer},
)
@api_view(["GET"])
def product_detail(request, slug):
    product = _detail_product(slug)
    return _detail_response(request, product, _product_links(product))


@vary_on_cookie
@extend_schema(
    operation_id="cars_product_retrieve",
    responses={200: LinkDetailSerializer, 404: LinkDetailNotFoundSerializer, 410: ProductDetailErrorSerializer},
)
@api_view(["GET"])
def link_detail(request, make, model, generation, product_slug):
    product = _detail_product(product_slug)
    links = list(_product_links(product))
    for link in links:
        gen = link.generation
        if (gen.car_model.make.slug, gen.car_model.slug, gen.slug) == (make, model, generation):
            return _detail_response(request, product, links, link)
    return Response(
        {"detail": "Не найдено", "product_path": product_path(product)},
        status=status.HTTP_404_NOT_FOUND,
    )
