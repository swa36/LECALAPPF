"""Поиск для привязок в редакторе: машины, виды лекал, товары."""

from django.db.models import Case, Exists, OuterRef, Value, When

from blog import labels
from blog.brands import pattern_kinds
from storefront.search import normalize_query, patterns_with_make_aliases, stem, word_matches, word_regex
from storefront.serializers import card_queryset_products
from storefront.visibility import visible_links, visible_products
from vehicles.models import CarModel, Generation, Make

LIMIT = 20


def cars(text):
    words = normalize_query(text)
    if not words:
        return []
    patterns = patterns_with_make_aliases(words)
    links = visible_links()
    # Машину без товаров не предлагаем. Марку — всегда: её товары могут быть известны только по разделу.
    sources = (
        ("makes", Make.objects.order_by("name"), ("name",)),
        (
            "car_models",
            CarModel.objects.filter(Exists(links.filter(generation__car_model=OuterRef("pk"))))
            .select_related("make").order_by("make__name", "name"),
            ("make__name", "name"),
        ),
        (
            "generations",
            Generation.objects.filter(Exists(links.filter(generation=OuterRef("pk"))))
            .select_related("car_model__make").order_by("car_model__make__name", "car_model__name", "-year_from"),
            ("car_model__make__name", "car_model__name", "name", "years"),
        ),
    )
    return [
        labels.option(kind, obj)
        for kind, rows, fields in sources
        for obj in rows.filter(word_matches(patterns, fields))[:LIMIT]
    ]


def categories(text):
    """Без запроса — весь список: видов лекал меньше двух десятков."""
    words = [stem(word) for word in normalize_query(text)]
    result = []
    for kind in pattern_kinds():
        name = f"{kind.name} {labels.kind_name(kind.slug, kind.name)}".casefold().replace("ё", "е")
        if all(word in name for word in words):
            result.append(labels.option("categories", kind))
    return result


def products(text):
    words = normalize_query(text)
    if not words:
        return []
    exact = Case(When(article_1C__iexact=text.strip(), then=Value(0)), default=Value(1))
    fields = ("name", "article_1C", "code_1C", "category__name")
    rows = (
        visible_products().filter(word_matches([word_regex(word) for word in words], fields))
        .alias(exact=exact).order_by("exact", "name", "pk")
    )
    return [labels.item(product) for product in card_queryset_products(rows)[:LIMIT]]
