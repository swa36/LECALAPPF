"""Ответы API: лента, статья для покупателя и статья для редактора."""

from collections import Counter

from django.db.models import Exists, OuterRef, Prefetch

from blog import labels, matching, publishing
from blog.blocks import article_video, product_ids
from blog.models import Article
from catalog.models import Category, Product
from storefront.card_media import card_media
from storefront.og_image import og_image_url
from storefront.paths import category_path, generation_path, make_path, model_path
from storefront.seo_text import truncate_words
from storefront.serializers import ProductCardSerializer, card_queryset_products
from storefront.views_products import prepare_fitments
from storefront.visibility import visible_links, visible_products
from vehicles.models import CarModel, Generation

FEED_PATH = "/blog/"
CAR_PATHS = {"makes": make_path, "car_models": model_path, "generations": generation_path}


def article_path(slug):
    return f"{FEED_PATH}{slug}/"


def image_payload(image):
    if image is None:
        return None
    return {"id": image.pk, "url": image.image.url, "width": image.width, "height": image.height}


def with_links(rows):
    return rows.select_related("cover").prefetch_related(
        "makes",
        Prefetch("car_models", CarModel.objects.select_related("make")),
        Prefetch("generations", Generation.objects.select_related("car_model__make")),
        "categories",
    )


def _teaser(article):
    return {
        "slug": article.slug or "",
        "title": article.title,
        "description": article.description,
        "cover": image_payload(article.cover),
    }


def latest():
    article = Article.objects.published().select_related("cover").defer("blocks", "draft").first()
    return _teaser(article) if article else None


def card(article):
    return {
        **_teaser(article),
        "id": article.pk,
        "cars": [labels.car_name(kind, obj) for kind in matching.CARS for obj in getattr(article, kind).all()],
        "kinds": [labels.kind_name(category.slug, category.name) for category in article.categories.all()],
        "published_at": article.published_at,
    }


def cards(rows):
    return [card(article) for article in with_links(rows.defer("blocks", "draft"))]


def facets(rows, chosen_makes, chosen_categories):
    """Счётчики фильтров: каждый ряд учитывает выбор в соседнем, поэтому пустых сочетаний не предлагаем."""

    def count(pairs):
        found = Counter()
        names = {}
        for _, slug, name in {tuple(pair) for pair in pairs}:
            found[slug] += 1
            names[slug] = name
        return sorted(
            ({"slug": slug, "name": names[slug], "count": number} for slug, number in found.items()),
            key=lambda facet: (-facet["count"], facet["name"]),
        )

    makes = set()
    for path in ("makes", "car_models__make", "generations__car_model__make"):
        makes.update(
            chosen_categories(rows).filter(**{f"{path}__isnull": False}).order_by()
            .values_list("pk", f"{path}__slug", f"{path}__name"),
        )
    categories = {
        (pk, slug, labels.kind_name(slug, name))
        for pk, slug, name in chosen_makes(rows).filter(categories__isnull=False).order_by()
        .values_list("pk", "categories__slug", "categories__name")
    }
    return {"makes": count(makes), "categories": count(categories)}


def _shown_categories(categories):
    """Разделы, где есть что показать, включая вложенные: у остальных страницы нет."""
    products = visible_products().filter(
        category__tree_id=OuterRef("tree_id"), category__lft__gte=OuterRef("lft"), category__rght__lte=OuterRef("rght"),
    )
    return set(
        Category.objects.filter(Exists(products), pk__in=[category.pk for category in categories])
        .order_by().values_list("pk", flat=True),
    )


def _links(options):
    """Метки статьи со ссылками в каталог; страницы машины или раздела без товаров нет — метка без ссылки."""
    links = visible_links()
    lookups = {"makes": "generation__car_model__make", "car_models": "generation__car_model", "generations": "generation"}
    result = []
    for kind, lookup in lookups.items():
        shown = set(links.filter(**{f"{lookup}__in": options[kind]}).order_by().values_list(lookup, flat=True)) \
            if options[kind] else set()
        result.extend(
            {"name": labels.car_name(kind, obj), "path": CAR_PATHS[kind](obj) if obj.pk in shown else None}
            for obj in options[kind]
        )
    categories = options["categories"]
    shown = _shown_categories(categories) if categories else set()
    kinds = [
        {
            "name": labels.kind_name(category.slug, category.name),
            "path": category_path(category) if category.pk in shown else None,
        }
        for category in categories
    ]
    return result, kinds


def _options(article, copy):
    """Выбранные машины и виды лекал: {поле: [объекты]}."""
    result = {}
    for kind in publishing.RELATIONS:
        rows = getattr(article, kind).model.objects.filter(pk__in=copy[kind])
        if kind == "car_models":
            rows = rows.select_related("make")
        if kind == "generations":
            rows = rows.select_related("car_model__make")
        result[kind] = list(rows)
    return result


def _product_cards(ids, price_field):
    products = card_queryset_products(visible_products()).in_bulk(ids)
    products = [products[pk] for pk in ids if pk in products]
    prepare_fitments(products)
    context = {"price_field": price_field, "card_media": card_media(products)}
    return [{"id": product.pk, "card": ProductCardSerializer(product, context=context).data} for product in products]


def _public_block(block, photos, shown):
    kind, data = block["type"], block["data"]
    if kind in ("paragraph", "warning"):
        fields = {"text": data["text"]}
    elif kind == "header":
        fields = {"text": data["text"], "level": data["level"]}
    elif kind == "list":
        fields = {"items": data["items"], "ordered": data["style"] == "ordered", "start": data.get("start", 1)}
    elif kind == "photo":
        image = photos.get(data["image"])
        fields = image and {"photo": {"image": image, "caption": data["caption"]}}
    elif kind == "video":
        video = article_video(data["url"])
        fields = video and {"video": video}
    else:
        fields = {"product": data["id"]} if data["id"] in shown else None
    return {"id": block["id"], "type": kind, **fields} if fields else None


def article_page(article, copy, price_field):
    """Страница статьи из живой версии или, для просмотра в редакторе, из правок."""
    photos = {image.pk: image for image in article.images.all()}
    images = {pk: image_payload(image) for pk, image in photos.items()}
    options = _options(article, copy)
    cars, kinds = _links(options)
    products = _product_cards(list(dict.fromkeys([*product_ids(copy["blocks"]), *copy["products"]])), price_field)
    shown = {product["id"] for product in products}
    blocks = (_public_block(block, images, shown) for block in copy["blocks"])
    cover = photos.get(copy["cover"])
    return {
        "id": article.pk,
        "slug": article.slug or "",
        "title": copy["title"],
        "description": copy["description"],
        "cover": image_payload(cover),
        "cars": [link["name"] for link in cars],
        "kinds": [link["name"] for link in kinds],
        "published_at": article.published_at,
        "modified_at": article.modified_at,
        "links": cars + kinds,
        "blocks": [block for block in blocks if block],
        "products": products,
        "related": cards(matching.related_articles(article)),
        "seo": {
            "title": copy["title"],
            "description": truncate_words(copy["description"] or copy["title"], 160),
            "canonical": article_path(article.slug) if article.slug else FEED_PATH,
            "noindex": article.status != Article.PUBLISHED,
            "image": og_image_url(cover.image) if cover else None,
        },
    }


def editor_state(article):
    return {
        "id": article.pk,
        "revision": article.revision,
        "published": article.status == Article.PUBLISHED,
        "slug": article.slug,
        "has_draft": article.draft is not None,
        "updated_at": article.updated_at,
        "published_at": article.published_at,
        "modified_at": article.modified_at,
    }


def editor_article(article):
    copy = publishing.working_copy(article)
    ids = [*copy["products"], *product_ids(copy["blocks"])]
    # Архивный товар редактор видит: его надо уметь убрать.
    products = card_queryset_products(Product.objects.filter(pk__in=ids))
    return {
        **editor_state(article),
        **copy,
        "options": [labels.option(kind, obj) for kind, rows in _options(article, copy).items() for obj in rows],
        "items": [labels.item(product) for product in products],
        "photos": [image_payload(image) for image in article.images.all()],
    }
