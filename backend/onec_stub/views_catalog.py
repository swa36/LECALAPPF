"""Существующие методы HTTP-сервиса 1С (контракт — 1c-api-openapi.yaml), данные — из базы сайта."""
import base64
import json
import math
import uuid

from django.db.models import Prefetch
from django.views.decorators.http import require_GET, require_POST

from catalog.models import Category, NameAdditionalAttributes, Product, TypePrices, ValueAdditionalAttributes
from onec_stub import NS
from onec_stub.auth import json_response, stub_endpoint
from onec_stub.cars import canonical_cars, product_zones, stub_applicability, stub_zones
from onec_stub.models import StubOrder

ROOT = "00000000-0000-0000-0000-000000000000"

def _product_item(product: Product, type_prices, zones: list[dict], canon: dict) -> dict:
    prices = getattr(product, "prices", None)
    item = {
        "ref_key": str(product.uuid_1C),
        "data_version": product.data_version,
        "parent_key": str(product.category.uuid_1C) if product.category else ROOT,
        "is_folder": False,
        "code": product.code_1C,
        "article": product.article_1C,
        "weight_numerator": 0,
        "description": product.name,
        "description_text": product.description,
        "picture_file_key": str(product.main_img_uuid) if product.main_img_uuid else None,
        "additional_attributes": [
            {"property_key": str(v.attribute_name.uuid_1C), "description": v.attribute_name.name_attribute,
             "value": v.value_attribute}
            for v in product.additional_attributes.all() if v.attribute_name
        ],
        "prices": [
            {"price_type_key": str(t.uuid_1C), "price_name": t.type_price,
             "price": float(getattr(prices, t.suffix, 0) or 0)}
            for t in type_prices if prices is not None and hasattr(prices, t.suffix)
        ],
        "in_stock": product.stock,
        "deletion_mark": product.is_archive,
    }
    # Новые поля по ТЗ «справочник автомобилей» (раздел 8.5) и зоны оклейки.
    item["site_name_template"], item["applicability"] = stub_applicability(product, canon)
    item["zones"] = product_zones(product, zones)
    return item


@stub_endpoint
@require_GET
def products(request):
    page = max(int(request.GET.get("page") or 1), 1)
    page_size = min(max(int(request.GET.get("page_size") or 200), 1), 500)
    queryset = (Product.objects.order_by("id").select_related("category__parent", "prices")
                .prefetch_related(Prefetch("additional_attributes",
                                           ValueAdditionalAttributes.objects.select_related("attribute_name"))))
    total = queryset.count()
    type_prices = list(TypePrices.objects.all())
    zones = stub_zones()
    canon = canonical_cars()
    chunk = queryset[(page - 1) * page_size: page * page_size]
    return json_response({
        "total": total, "page": page, "page_size": page_size,
        "pages": max(math.ceil(total / page_size), 1),
        "items": [_product_item(p, type_prices, zones, canon) for p in chunk],
    })


@stub_endpoint
@require_GET
def categories(request):
    return json_response({"value": [
        {"ref_key": str(c.uuid_1C), "parent_key": str(c.parent.uuid_1C) if c.parent else ROOT,
         "description": c.name}
        for c in Category.objects.select_related("parent")
    ]})


@stub_endpoint
@require_GET
def attributes(request):
    return json_response({"value": [{"ref_key": str(a.uuid_1C), "description": a.name_attribute}
                            for a in NameAdditionalAttributes.objects.all()]})


@stub_endpoint
@require_GET
def pricetypes(request):
    return json_response({"value": [{"ref_key": str(t.uuid_1C), "description": t.type_price}
                            for t in TypePrices.objects.all()]})


@stub_endpoint
@require_GET
def orders_in_shipping(request):
    return json_response({"value": []})


def general_images(product: Product) -> list[dict]:
    """Общие фото товара в формате product-images (ТЗ 8.5: + id, order, version)."""
    images = []
    for position, img in enumerate(product.images.order_by("id"), start=1):
        try:
            with img.image.open("rb") as file:
                data = file.read()
        except (OSError, ValueError):
            continue
        file_uuid = str(uuid.uuid5(NS, img.image.name))
        images.append({"file_uuid": file_uuid, "id": file_uuid, "is_main": img.main, "order": position,
                       "version": file_uuid[:8], "data_base64": base64.b64encode(data).decode()})
    return images


@stub_endpoint
@require_GET
def product_images(request, product_id):
    try:
        key = uuid.UUID(product_id)
    except ValueError:
        return json_response({"error": "Некорректный UUID товара", "code": "INVALID_UUID"}, status=400)
    product = Product.objects.filter(uuid_1C=key).first()
    applicability = request.GET.get("applicability")
    if product is None:
        images = []
    elif applicability:
        from onec_stub.views_vehicles import applicability_images

        images = applicability_images(product, applicability)
    else:
        images = general_images(product)
    return json_response({"nomenclature_key": str(key), "images": images})


@stub_endpoint
@require_POST
def order(request):
    try:
        body = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return json_response({"error": "Тело не JSON в UTF-8", "code": "BAD_REQUEST"}, status=400)
    if not body.get("Покупатель") or not body.get("Товары"):
        return json_response({"error": "Нужны Покупатель и непустые Товары", "code": "BAD_REQUEST"}, status=400)
    number = str(body.get("Номер") or "")
    if number and StubOrder.objects.filter(number=number).exists():
        return json_response({"error": f'Номер "{number}" не уникально', "code": "DUPLICATE"}, status=400)
    stored = StubOrder.objects.create(ref_key=uuid.uuid4(), number=number, body=body)
    return json_response({"ref_key": str(stored.ref_key)})
