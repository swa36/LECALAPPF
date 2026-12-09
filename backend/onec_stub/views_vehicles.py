"""Новые методы 1С по ТЗ «справочник автомобилей»: zones, generation-images, фото связок."""
import base64

from django.views.decorators.http import require_GET

from catalog.models import Product
from onec_stub.auth import json_response, stub_endpoint
from onec_stub.cars import canonical_cars, photo_descriptors, stub_applicability, stub_zones
from onec_stub.pictures import generation_picture, link_picture
from vehicles.models import Generation


def _with_data(descriptors: list[dict], render) -> list[dict]:
    return [dict(d, file_uuid=d["id"], data_base64=base64.b64encode(render(d)).decode()) for d in descriptors]


def applicability_images(product: Product, link_id: str) -> list[dict]:
    _, entries = stub_applicability(product)
    entry = next((e for e in entries if e["id"] == link_id), None)
    if entry is None or not entry["images"]:
        return []
    main = product.images.filter(main=True).first() or product.images.first()
    base = None
    if main:
        try:
            with main.image.open("rb") as file:
                base = file.read()
        except (OSError, ValueError):
            base = None
    caption = f"для {entry['make']} {entry['model']} ({entry['generation']})".replace(" ()", "")
    return _with_data(entry["images"], lambda d: link_picture(base, f"{caption} · фото {d['order']}"))


def _generation_title(generation_id: str) -> str | None:
    generation = Generation.objects.select_related("car_model__make").filter(uuid_1C=generation_id).first()
    if generation:
        return f"{generation.car_model.make.name} {generation.car_model.name} {generation.name}".strip()
    canon = canonical_cars()
    for product in Product.objects.select_related("category__parent"):
        _, entries = stub_applicability(product, canon)
        if entries and entries[0]["generation_id"] == generation_id:
            e = entries[0]
            return f"{e['make']} {e['model']} {e['generation']}".strip()
    return None


@stub_endpoint
@require_GET
def generation_images(request, generation_id):
    title = _generation_title(generation_id)
    if title is None:
        return json_response({"images": []})
    return json_response({"images": _with_data(photo_descriptors(generation_id, 1),
                                               lambda d: generation_picture(title))})


@stub_endpoint
@require_GET
def zones(request):
    return json_response({"value": stub_zones()})
