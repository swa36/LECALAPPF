from django.db.models import Count, Prefetch, Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from storefront.make_aliases import MAKE_ALIASES
from storefront.og_image import og_image_url
from storefront.paths import generation_path, make_path, model_path
from storefront.seo_text import vehicle_seo
from storefront.serializers import (
    CarModelDetailSerializer,
    CarNotFoundSerializer,
    GenerationDetailSerializer,
    MakeDetailSerializer,
    MakeListSerializer,
    generation_title,
    vehicle_title,
)
from storefront.visibility import visible_links
from vehicles.models import Generation, GenerationImage, Make


def visible_makes():
    return (
        Make.objects.annotate(count=Count(
            "car_models__generations__applicability",
            filter=Q(car_models__generations__applicability__in=visible_links()),
        ))
        .filter(count__gt=0)
        .order_by("sort_order", "name", "pk")
    )


def _visible_generations():
    images = GenerationImage.objects.exclude(image="").order_by("order", "pk")
    return (
        Generation.objects.annotate(count=Count("applicability", filter=Q(applicability__in=visible_links())))
        .filter(count__gt=0)
        .select_related("car_model__make")
        .prefetch_related(Prefetch("images", queryset=images, to_attr="site_images"))
        .order_by("-year_from", "pk")
    )


def _photo_url(field) -> str | None:
    return field.url if field else None


def _make_data(make):
    return {
        "name": make.name,
        "path": make_path(make),
        "logo": _photo_url(make.logo),
        "photo": _photo_url(make.photo),
    }


def visible_make_data():
    return [
        {**_make_data(make), "slug": make.slug, "count": make.count, "aliases": MAKE_ALIASES.get(make.slug, [])}
        for make in visible_makes()
    ]


def _generation_main_image(generation):
    images = generation.site_images
    if not images:
        return None
    return next((image for image in images if image.is_main), images[0])


def _generation_image(generation):
    main = _generation_main_image(generation)
    return main.image.url if main else None


def _admin_photo(car_model):
    """Фото из админки: модели, иначе марки."""
    return _photo_url(car_model.photo) or _photo_url(car_model.make.photo)


def _generation_tile_image(generation):
    """Плитка поколения и «Ваш автомобиль»: фото 1С → модели → марки."""
    return _generation_image(generation) or _admin_photo(generation.car_model)


def _og_url(*fields):
    """Превью для ссылок из первого непустого поля; пустое поле в og_image_url не передаём."""
    for field in fields:
        url = og_image_url(field) if field else None
        if url:
            return url
    return None


def _generation_field(generation):
    main = _generation_main_image(generation) if generation else None
    return main.image if main else None


@extend_schema(responses=MakeListSerializer(many=True))
@api_view(["GET"])
def make_list(request):
    return Response(MakeListSerializer(visible_make_data(), many=True).data)


@extend_schema(operation_id="cars_make_retrieve", responses={200: MakeDetailSerializer, 404: CarNotFoundSerializer})
@api_view(["GET"])
def make_detail(request, make):
    car_make = get_object_or_404(Make, slug=make)
    generations = _visible_generations().filter(car_model__make=car_make).order_by(
        "car_model__name", "car_model_id", "-year_from", "pk",
    )
    models = {}
    for generation in generations:
        model = generation.car_model
        # Плитка модели: фото модели → фото поколения из 1С → фото марки.
        summary = models.setdefault(model.pk, {
            "name": model.name, "path": model_path(model), "image": _photo_url(model.photo), "count": 0,
        })
        summary["count"] += generation.count
        if summary["image"] is None:
            summary["image"] = _generation_image(generation)
    if not models:
        raise NotFound()
    for summary in models.values():
        summary["image"] = summary["image"] or _photo_url(car_make.photo)

    data = _make_data(car_make)
    data.update(
        breadcrumbs=[{"name": car_make.name, "path": data["path"]}],
        models=list(models.values()),
        seo={
            **vehicle_seo(
                "make", car_make.name, sum(model["count"] for model in models.values()), models=len(models),
            ),
            "canonical": data["path"],
            "image": _og_url(car_make.photo),
        },
    )
    return Response(MakeDetailSerializer(data).data)


@extend_schema(operation_id="cars_model_retrieve", responses={200: CarModelDetailSerializer, 404: CarNotFoundSerializer})
@api_view(["GET"])
def model_detail(request, make, model):
    generations = list(_visible_generations().filter(car_model__make__slug=make, car_model__slug=model))
    if not generations:
        raise NotFound()

    car_model = generations[0].car_model
    parent = car_model.make
    path = model_path(car_model)
    data = {
        "name": car_model.name,
        "path": path,
        "breadcrumbs": [{"name": parent.name, "path": make_path(parent)}, {"name": car_model.name, "path": path}],
        "generations": [
            {
                "title": generation_title(gen),
                "years": gen.years,
                "path": generation_path(gen),
                "image": _generation_tile_image(gen),
                "count": gen.count,
            }
            for gen in generations
        ],
        "seo": {
            **vehicle_seo("model", f"{parent.name} {car_model.name}", sum(gen.count for gen in generations)),
            "canonical": path,
            "image": _og_url(
                car_model.photo,
                _generation_field(next((gen for gen in generations if gen.site_images), None)),
                parent.photo,
            ),
        },
    }
    return Response(CarModelDetailSerializer(data).data)


@extend_schema(
    operation_id="cars_generation_retrieve", responses={200: GenerationDetailSerializer, 404: CarNotFoundSerializer},
)
@api_view(["GET"])
def generation_detail(request, make, model, generation):
    gen = get_object_or_404(
        _visible_generations(), car_model__make__slug=make, car_model__slug=model, slug=generation,
    )
    car_model = gen.car_model
    parent = car_model.make
    title = generation_title(gen)
    path = generation_path(gen)
    data = {
        "title": title,
        "years": gen.years,
        "path": path,
        # Без фото из 1С — фото модели или марки из админки (одно).
        "images": [image.image.url for image in gen.site_images] or list(filter(None, [_admin_photo(car_model)])),
        "breadcrumbs": [
            {"name": parent.name, "path": make_path(parent)},
            {"name": car_model.name, "path": model_path(car_model)},
            {"name": title, "path": path},
        ],
        "seo": {
            **vehicle_seo("generation", vehicle_title(gen), gen.count),
            "canonical": path,
            "image": _og_url(_generation_field(gen), car_model.photo, parent.photo),
        },
    }
    return Response(GenerationDetailSerializer(data).data)
