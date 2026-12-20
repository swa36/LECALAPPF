"""Товарные фиды сайта.

- /feeds/yandex.xml — YML для Яндекс Директа (товарная кампания) и Яндекс Бизнеса;
- /feeds/google.xml — RSS 2.0 для Google Merchant Center.

Предложение — страница сайта с ценой: связка «товар × машина» (/cars/…/) или товар без связок
(/product/…/), как в sitemap. Без цены («Узнать цену») и без фото товар в фиды не попадает.
Наличие — всегда «в наличии» (так решил владелец, на сайте тоже нет «под заказ»).

Фиды собираются вместе, раз в FEED_MAX_AGE, при первом запросе после устаревания
(manage.py build_site_feeds — вручную). Файлы лежат рядом с фидами маркетплейсов.
"""

import html
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.db.models import Prefetch
from django.utils.html import strip_tags
from lxml import etree

from catalog.models import Category, Images
from shop.models import InvoiceSettings
from storefront.paths import link_path, product_path
from storefront.seo_text import truncate_words
from storefront.serializers import generation_title
from storefront.views_products import page_name_and_description
from storefront.visibility import visible_products
from vehicles.models import Applicability, ApplicabilityImage

SHOP_NAME = "LEKALA PPF"
BRAND = "LekalaPPF"
IMAGES_LIMIT = 10
FEED_MAX_AGE = timedelta(hours=1)
FEED_FILES = {"yandex": "site_yandex.xml", "google": "site_google.xml"}
GOOGLE_NS = "http://base.google.com/ns/1.0"
MSK = timezone(timedelta(hours=3))


@dataclass
class Offer:
    id: str
    path: str
    name: str
    description: str
    price: Decimal
    category_id: int
    article: str
    images: list[str]
    vehicle: dict[str, str] = field(default_factory=dict)


def feeds_dir() -> Path:
    return Path(settings.BASE_DIR) / "feed_for_marketplace"


def feed_file(kind: str) -> Path:
    return feeds_dir() / FEED_FILES[kind]


def _site_url() -> str:
    return settings.SITE_URL.rstrip("/")


def plain_text(value: str) -> str:
    """Текст без HTML-тегов и лишних пробелов; переносы строк сохраняются."""
    text = html.unescape(strip_tags(value)).replace("\xa0", " ")
    lines = (re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def _image_urls(*groups) -> list[str]:
    return [image.image.url for group in groups for image in group][:IMAGES_LIMIT]


def collect_offers() -> list[Offer]:
    product_images = Prefetch(
        "images", queryset=Images.objects.exclude(image="").order_by("-main", "pk"), to_attr="site_images",
    )
    link_images = Prefetch(
        "images", queryset=ApplicabilityImage.objects.exclude(image="").order_by("order", "pk"), to_attr="site_images",
    )
    links = Prefetch(
        "applicability",
        to_attr="site_links",
        queryset=(
            Applicability.objects
            .select_related("generation__car_model__make")
            .prefetch_related(link_images)
            .order_by("generation__car_model__make__name", "generation__car_model__name", "-generation__year_from", "pk")
        ),
    )
    products = (
        visible_products()
        .filter(prices__retail_price__gt=0, category__isnull=False)
        .select_related("prices")
        .prefetch_related(product_images, links)
        .order_by("pk")
    )
    offers = []
    for product in products:
        common = {
            "price": product.prices.retail_price,
            "category_id": product.category_id,
            "article": product.article_1C or "",
        }
        if not product.site_links:
            name, description = page_name_and_description(product, [])
            images = _image_urls(product.site_images)
            if images:
                offers.append(Offer(
                    id=f"P{product.pk}", path=product_path(product), name=name,
                    description=plain_text(description), images=images, **common,
                ))
            continue
        for link in product.site_links:
            name, description = page_name_and_description(product, product.site_links, link)
            images = _image_urls(link.site_images, product.site_images)
            if not images:
                continue
            generation = link.generation
            offers.append(Offer(
                id=f"L{link.pk}", path=link_path(link), name=name,
                description=plain_text(description), images=images,
                vehicle={
                    "Марка": generation.car_model.make.name,
                    "Модель": generation.car_model.name,
                    "Поколение": generation_title(generation),
                },
                **common,
            ))
    return offers


def _categories(offers):
    """Разделы с предложениями и их предки — в порядке дерева: [(pk, parent_id, name)]."""
    rows = list(Category.objects.order_by("tree_id", "lft", "pk").values_list("pk", "parent_id", "name"))
    needed = {offer.category_id for offer in offers}
    for pk, parent_id, _ in reversed(rows):
        if pk in needed and parent_id is not None:
            needed.add(parent_id)
    return [row for row in rows if row[0] in needed]


def _price(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01'))}".removesuffix(".00")


def _sub(parent, tag, text=None, **attrs):
    element = etree.SubElement(parent, tag, **attrs)
    if text is not None:
        element.text = str(text)
    return element


def _company_name() -> str:
    requisites = InvoiceSettings.objects.filter(pk=1).only("company_name").first()
    return requisites.company_name if requisites else SHOP_NAME


def build_yandex(offers, categories, now) -> bytes:
    site = _site_url()
    root = etree.Element("yml_catalog", date=now.isoformat(timespec="seconds"))
    shop = _sub(root, "shop")
    _sub(shop, "name", SHOP_NAME)
    _sub(shop, "company", _company_name())
    _sub(shop, "url", f"{site}/")
    _sub(_sub(shop, "currencies"), "currency", id="RUR", rate="1")
    category_list = _sub(shop, "categories")
    for pk, parent_id, name in categories:
        attrs = {"id": str(pk)}
        if parent_id is not None:
            attrs["parentId"] = str(parent_id)
        _sub(category_list, "category", name, **attrs)
    offer_list = _sub(shop, "offers")
    for offer in offers:
        item = _sub(offer_list, "offer", id=offer.id, available="true")
        _sub(item, "url", site + offer.path)
        _sub(item, "price", _price(offer.price))
        _sub(item, "currencyId", "RUR")
        _sub(item, "categoryId", offer.category_id)
        for image in offer.images:
            _sub(item, "picture", site + image)
        _sub(item, "delivery", "true")
        _sub(item, "name", offer.name)
        _sub(item, "vendor", BRAND)
        if offer.article:
            _sub(item, "vendorCode", offer.article)
        _sub(item, "description", truncate_words(offer.description, 3000))
        for name, value in offer.vehicle.items():
            if value:
                _sub(item, "param", value, name=name)
    return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding="UTF-8")


def build_google(offers, categories) -> bytes:
    site = _site_url()
    names = {pk: (parent_id, name) for pk, parent_id, name in categories}

    def product_type(pk):
        parts = []
        while pk is not None and pk in names:
            pk, name = names[pk]
            parts.append(name)
        return " > ".join(reversed(parts))

    g = f"{{{GOOGLE_NS}}}"
    root = etree.Element("rss", version="2.0", nsmap={"g": GOOGLE_NS})
    channel = _sub(root, "channel")
    _sub(channel, "title", SHOP_NAME)
    _sub(channel, "link", f"{site}/")
    _sub(channel, "description", "Защитные плёнки и лекала для автомобилей")
    types = {}
    for offer in offers:
        item = _sub(channel, "item")
        _sub(item, g + "id", offer.id)
        _sub(item, g + "title", truncate_words(offer.name, 150))
        _sub(item, g + "description", truncate_words(offer.description, 5000))
        _sub(item, g + "link", site + offer.path)
        _sub(item, g + "image_link", site + offer.images[0])
        for image in offer.images[1:]:
            _sub(item, g + "additional_image_link", site + image)
        _sub(item, g + "availability", "in_stock")
        _sub(item, g + "price", f"{offer.price.quantize(Decimal('0.01'))} RUB")
        _sub(item, g + "condition", "new")
        _sub(item, g + "brand", BRAND)
        if offer.article:
            _sub(item, g + "mpn", offer.article)
        _sub(item, g + "identifier_exists", "no")
        if offer.category_id not in types:
            types[offer.category_id] = product_type(offer.category_id)
        if types[offer.category_id]:
            _sub(item, g + "product_type", truncate_words(types[offer.category_id], 750))
    return etree.tostring(root, pretty_print=True, xml_declaration=True, encoding="UTF-8")


def _write_atomically(path: Path, data: bytes):
    """Сначала во временный файл: робот никогда не получит недописанный фид."""
    temporary = path.with_name(f".{path.name}.{uuid4().hex}.tmp")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def build_site_feeds() -> int:
    """Собирает оба фида. Возвращает число предложений."""
    offers = collect_offers()
    categories = _categories(offers)
    directory = feeds_dir()
    directory.mkdir(parents=True, exist_ok=True)
    _write_atomically(feed_file("yandex"), build_yandex(offers, categories, datetime.now(MSK)))
    _write_atomically(feed_file("google"), build_google(offers, categories))
    return len(offers)


def is_fresh(path: Path) -> bool:
    try:
        age = datetime.now().timestamp() - path.stat().st_mtime
    except FileNotFoundError:
        return False
    return age < FEED_MAX_AGE.total_seconds()
