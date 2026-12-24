"""Какие статьи показать в карточке товара и во скольких карточках покажется статья."""

from django.db.models import Case, Count, Exists, OuterRef, Q, Value, When

from blog.brands import category_makes, product_make_id
from blog.models import Article, ArticleItem
from catalog.models import Category
from storefront.visibility import is_visible, visible_products
from vehicles.models import Applicability, Generation, Make

CARD_LIMIT = 3
CARS = ("makes", "car_models", "generations")


def linked(name, ids=None):
    """Статья привязана по этому полю (к одному из ids, если они заданы)."""
    field = Article._meta.get_field(name)
    rows = field.remote_field.through.objects.filter(article_id=OuterRef("pk"))
    if ids is not None:
        rows = rows.filter(**{f"{field.m2m_reverse_field_name()}_id__in": ids})
    return Exists(rows)


def _product_cars(product):
    """Машины товара: [(марка, модель, поколение)]; без связок — только марка из раздела."""
    rows = list(product.applicability.order_by().values_list(
        "generation__car_model__make_id", "generation__car_model_id", "generation_id",
    ))
    if rows:
        return rows
    make = product_make_id(product)
    return [(make, None, None)] if make else []


def _fits(cars):
    """Условия «статья про эту машину» от точного к общему: поколение, модель, марка."""
    return [
        linked(name, {car[index] for car in cars if car[index]})
        for name, index in (("generations", 2), ("car_models", 1), ("makes", 0))
    ]


def articles_for_product(product, generation_id=None, limit=CARD_LIMIT):
    """generation_id — машина, на странице которой открыт товар: статьи о ней идут первыми."""
    if not is_visible(product):
        return Article.objects.none()
    cars = _product_cars(product)
    current = _fits([car for car in cars if car[2] == generation_id]) if generation_id else []
    anywhere = _fits(cars)
    categories = product.category.get_ancestors(include_self=True).values("pk") if product.category else []
    category = linked("categories", categories)

    about_cars = linked("makes") | linked("car_models") | linked("generations")
    about_kinds = linked("categories")
    match = (
        (about_cars | about_kinds)
        & (~about_cars | anywhere[0] | anywhere[1] | anywhere[2])
        & (~about_kinds | category)
    )
    pinned = Exists(ArticleItem.objects.filter(product=product, article=OuterRef("pk")))
    order = [pinned, *(match & fits for fits in [*current, *anywhere]), match]
    rank = Case(*(When(condition, then=Value(i)) for i, condition in enumerate(order)), default=Value(len(order)))
    return (
        Article.objects.published()
        .filter(pinned | Q(for_all=True) | match)
        .alias(rank=rank)
        .order_by("rank", "-published_at", "-pk")[:limit]
    )


def about_makes(makes):
    """Статьи о марках целиком, об их моделях или поколениях."""
    return Q(makes__in=makes) | Q(car_models__make__in=makes) | Q(generations__car_model__make__in=makes)


def article_makes(article):
    return Make.objects.filter(
        Q(blog_articles=article)
        | Q(car_models__blog_articles=article)
        | Q(car_models__generations__blog_articles=article),
    ).order_by()


def related_articles(article, limit=CARD_LIMIT):
    shared = about_makes(article_makes(article).values("pk")) | Q(categories__in=article.categories.values("pk"))
    ids = Article.objects.published().filter(shared).exclude(pk=article.pk).order_by().values("pk")
    return Article.objects.filter(pk__in=ids)[:limit]


def _inside(category_ids):
    """Разделы вместе со всем, что в них лежит."""
    return Category.objects.get_queryset_descendants(
        Category.objects.filter(pk__in=category_ids), include_self=True,
    ).values("pk")


def coverage(links):
    """Во скольких карточках покажется статья с такими привязками.

    by_match не включает выбранные напрямую товары. brand_only — товары «на всю марку», которые статья
    про модель или поколение не заденет: у них известна только марка.
    """
    chosen = {name: links.get(name) or [] for name in (*CARS, "categories", "products")}
    direct = Q(pk__in=chosen["products"])
    about_cars = any(chosen[name] for name in CARS)

    own_cars = Applicability.objects.filter(product=OuterRef("pk"))
    match, brand_only = Q(), Q(pk__in=[])
    if about_cars:
        generations = Generation.objects.filter(
            Q(pk__in=chosen["generations"])
            | Q(car_model__in=chosen["car_models"])
            | Q(car_model__make__in=chosen["makes"]),
        )
        by_category = category_makes()

        def of_makes(makes):
            inside = [category for category, make in by_category.items() if make in makes]
            return ~Exists(own_cars) & Q(category__in=inside)

        whole = set(chosen["makes"])
        partial = set(Make.objects.filter(
            Q(car_models__in=chosen["car_models"]) | Q(car_models__generations__in=chosen["generations"]),
        ).order_by().values_list("pk", flat=True)) - whole
        match = Exists(own_cars.filter(generation__in=generations)) | of_makes(whole)
        brand_only = of_makes(partial)
    if chosen["categories"]:
        kind = Q(category__in=_inside(chosen["categories"]))
        match, brand_only = match & kind, brand_only & kind
    if links.get("for_all"):
        match, brand_only = Q(), Q(pk__in=[])
    elif not about_cars and not chosen["categories"]:
        match = Q(pk__in=[])

    counts = visible_products().aggregate(
        direct=Count("pk", filter=direct),
        by_match=Count("pk", filter=match & ~direct),
        brand_only=Count("pk", filter=brand_only & ~direct),
    )
    return {"count": counts["direct"] + counts["by_match"], **counts}
