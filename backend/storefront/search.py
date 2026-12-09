import re
from itertools import chain
from unicodedata import name as unicode_name

from django.db.models import Exists, OuterRef, Q

from catalog.models import Product
from storefront.make_aliases import MAKE_ALIASES
from storefront.paths import make_path, model_path
from storefront.serializers import card_queryset_links, card_queryset_products
from storefront.visibility import visible_links, visible_products
from vehicles.models import Applicability, CarModel, Make


STOP_WORDS = {"для", "на", "в", "во", "и", "с", "со", "по", "к", "от", "под"}
STEM_ENDINGS = "аеиоуыэюяйь"
VEHICLE_LIMIT = 10


def normalize_query(q: str) -> list[str]:
    words = re.findall(r"\w+", q.lower().replace("ё", "е"))
    return [word for word in words if word not in STOP_WORDS and (len(word) >= 2 or word.isdigit())][:8]


def stem(word: str) -> str:
    if len(word) < 4 or not all(char.isalpha() and unicode_name(char, "").startswith("CYRILLIC ") for char in word):
        return word
    for _ in range(2):
        if len(word) == 3 or word[-1].lower() not in STEM_ENDINGS:
            break
        word = word[:-1]
    return word


def _literal_regex(word: str) -> str:
    return re.escape(word).replace("е", "[её]")


def word_regex(word: str) -> str:
    return _literal_regex(stem(word))


def _word_matches(patterns, fields):
    criteria = Q()
    for pattern in patterns:
        matches = Q()
        for field in fields:
            matches |= Q(**{f"{field}__iregex": pattern})
        criteria &= matches
    return criteria


def _alias_slugs(word: str) -> list[str]:
    root = stem(word).replace("ё", "е")
    if len(root) < 3 or not root.isalpha():
        return []
    return [
        slug for slug, names in MAKE_ALIASES.items()
        if any(name.replace("ё", "е").startswith(root) for name in names)
    ]


def _patterns_with_make_aliases(words: list[str]) -> list[str]:
    """Русское название марки («тойоту») совпадает и с её латинским именем."""
    slugs_by_word = {word: _alias_slugs(word) for word in words}
    all_slugs = {slug for slugs in slugs_by_word.values() for slug in slugs}
    names = dict(Make.objects.filter(slug__in=all_slugs).values_list("slug", "name")) if all_slugs else {}
    patterns = []
    for word in words:
        alternatives = [word_regex(word), *(re.escape(names[slug]) for slug in slugs_by_word[word] if slug in names)]
        patterns.append(alternatives[0] if len(alternatives) == 1 else "(?:" + "|".join(alternatives) + ")")
    return patterns


def search_items(words: list[str], *, query: str | None = None) -> list[tuple[str, int, str, str]]:
    if not words:
        return []

    patterns = _patterns_with_make_aliases(words)
    product_fields = ("article_1C", "code_1C", "category__name")
    link_fields = (
        "site_name", "generation__car_model__make__name", "generation__car_model__name",
        "generation__name", "generation__years",
        *(f"product__{field}" for field in product_fields),
    )
    products = visible_products()
    links = (
        visible_links(products).filter(_word_matches(patterns, link_fields)).order_by()
        .values_list("pk", "site_name", "product__article_1C")
    )
    standalone = (
        products.filter(_word_matches(patterns, ("name", *product_fields)), applicability__isnull=True)
        .order_by()
        .values_list("pk", "name", "article_1C")
    )

    exact_article = (" ".join(words) if query is None else query.strip()).casefold()

    def sort_key(row):
        _, pk, name, article = row
        return article.casefold() != exact_article, name, pk

    return sorted(chain(
        (("link", *row) for row in links),
        (("product", *row) for row in standalone),
    ), key=sort_key)


def load_search_page(rows: list[tuple[str, int, str, str]]) -> list[Applicability | Product]:
    link_ids = [pk for kind, pk, _, _ in rows if kind == "link"]
    product_ids = [pk for kind, pk, _, _ in rows if kind == "product"]
    items = {
        "link": card_queryset_links(Applicability.objects.all()).in_bulk(link_ids),
        "product": card_queryset_products(Product.objects.all()).in_bulk(product_ids),
    }
    return [items[kind][pk] for kind, pk, _, _ in rows if pk in items[kind]]


def _prefix_regex(words):
    return "^(?:" + "|".join(_literal_regex(word) for word in words) + ")"


def _make_prefix_matches(words, *, field_prefix=""):
    prefixes = tuple(word for word in words if len(word) >= 3 and word.isalpha())
    aliases = [
        slug for slug, names in MAKE_ALIASES.items()
        if prefixes and any(name.replace("ё", "е").startswith(prefixes) for name in names)
    ]
    return Q(**{f"{field_prefix}name__iregex": _prefix_regex(words)}) | Q(**{f"{field_prefix}slug__in": aliases})


def _model_suggestions(models, matches, limit):
    return [
        {"kind": "model", "name": model.name, "title": f"{model.make.name} {model.name}", "path": model_path(model)}
        for model in models.filter(matches)[:limit]
    ]


def search_vehicles(words: list[str]) -> list[dict]:
    if not words:
        return []

    words = list(dict.fromkeys(words))
    links = visible_links()
    models = (
        CarModel.objects.filter(Exists(links.filter(generation__car_model=OuterRef("pk"))))
        .select_related("make").order_by("name", "pk")
    )
    if len(words) > 1:
        matches = Q()
        for make_word in words:
            matches |= _make_prefix_matches([make_word], field_prefix="make__") & Q(
                name__iregex=_prefix_regex(word for word in words if word != make_word),
            )
        suggestions = _model_suggestions(models, matches, VEHICLE_LIMIT)
        if suggestions:
            return suggestions

    makes = Make.objects.filter(
        Exists(links.filter(generation__car_model__make=OuterRef("pk"))),
    ).filter(_make_prefix_matches(words)).order_by("sort_order", "name", "pk")[:VEHICLE_LIMIT]
    suggestions = [
        {"kind": "make", "name": make.name, "title": make.name, "path": make_path(make)} for make in makes
    ]
    if len(words) == 1 and len(suggestions) < VEHICLE_LIMIT:
        suggestions.extend(_model_suggestions(
            models, Q(name__iregex=_prefix_regex(words)), VEHICLE_LIMIT - len(suggestions),
        ))
    return suggestions
