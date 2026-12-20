from operator import attrgetter

from django.db.models import Count
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound
from rest_framework.response import Response

from catalog.models import Category
from storefront.legacy import legacy_target
from storefront.paths import category_path
from storefront.seo_text import category_heading, category_seo, make_tokens
from storefront.serializers import CategoryDetailSerializer, CategoryNotFoundSerializer, CategoryTreeSerializer
from storefront.visibility import visible_products
from vehicles.models import Make


def _category_nodes(*, roots_only=False):
    counts = dict(
        visible_products()
        .filter(category_id__isnull=False)
        .order_by()
        .values_list("category_id")
        .annotate(count=Count("pk"))
    )
    categories = list(Category.objects.order_by("name", "pk").only("name", "slug", "slug_path", "parent_id", "lft"))

    # В каждом дереве lft потомка больше lft предка.
    for category in sorted(categories, key=attrgetter("lft"), reverse=True):
        count = counts.get(category.pk, 0)
        if count and category.parent_id is not None:
            counts[category.parent_id] = counts.get(category.parent_id, 0) + count

    nodes = {
        category.pk: {
            "name": category.name,
            "slug": category.slug,
            "slug_path": category.slug_path,
            "path": category_path(category),
            "count": counts[category.pk],
            "parent_id": category.parent_id,
            "children": [],
        }
        for category in categories
        if counts.get(category.pk) and category.slug_path
    }
    parent_ids = {category.pk: category.parent_id for category in categories}
    for node in nodes.values():
        parent_id = node["parent_id"]
        while parent_id is not None and parent_id not in nodes:
            parent_id = parent_ids[parent_id]
        node["parent_id"] = parent_id
        if parent_id is not None and not roots_only:
            nodes[parent_id]["children"].append(node)
    return nodes


@extend_schema(
    parameters=[OpenApiParameter(
        "depth", int, description="При depth=1 возвращаются только корневые категории с пустыми children.",
    )],
    responses=CategoryTreeSerializer(many=True),
)
@api_view(["GET"])
def category_tree(request):
    roots_only = request.query_params.get("depth") == "1"
    roots = [node for node in _category_nodes(roots_only=roots_only).values() if node["parent_id"] is None]
    return Response(CategoryTreeSerializer(roots, many=True).data)


@extend_schema(responses={200: CategoryDetailSerializer, 404: CategoryNotFoundSerializer})
@api_view(["GET"])
def category_detail(request, slug_path):
    nodes = _category_nodes()
    category = next((node for node in nodes.values() if node["slug_path"] == slug_path), None)
    if category is None:
        target = legacy_target(slug_path, nodes.values())
        if target:
            # Nuxt обрабатывает тот же ответ, что и при переносе карточки автомобиля.
            return Response({"detail": "Адрес изменился", "product_path": target}, status=404)
        raise NotFound()

    breadcrumbs = [category]
    parent_id = category["parent_id"]
    while parent_id is not None:
        parent = nodes[parent_id]
        breadcrumbs.append(parent)
        parent_id = parent["parent_id"]
    breadcrumbs.reverse()

    names = [crumb["name"] for crumb in breadcrumbs]
    makes = frozenset(make_tokens(name) for name in Make.objects.values_list("name", flat=True))
    data = {
        **category,
        "h1": category_heading(names, makes),
        "breadcrumbs": breadcrumbs,
        "seo": {
            **category_seo(names, category["count"], makes),
            "canonical": category["path"],
        },
    }
    return Response(CategoryDetailSerializer(data).data)
