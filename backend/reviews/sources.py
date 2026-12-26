"""Чтение отзывов с площадок. Ошибка или незнакомый ответ — исключение: половина списка хуже, чем ничего."""
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from urllib.parse import urlparse

from django.utils.dateparse import parse_datetime

from catalog.models import Product
from reviews.models import Review
from src.lekala_class.class_marketplace.Avito import AvitoExchange
from src.lekala_class.class_marketplace.WB import FeedbacksWB
from wildberries.models import WBData

# Покупатели пишут это в поле «Недостатки», когда недостатков нет.
NO_CONS = {
    "", "нет", "нету", "их нет", "недостатков нет", "нет недостатков", "без недостатков", "не обнаружено",
    "не обнаружил", "не обнаружила", "не выявлено", "не нашел", "не нашла", "отсутствуют", "пока нет",
}


@dataclass
class SourceReview:
    external_id: str
    rating: int
    posted_at: datetime
    product_id: int | None
    product_title: str
    text: str = ""
    pros: str = ""
    cons: str = ""
    # Номер фото на площадке → адрес самого большого снимка, по порядку.
    photos: dict[str, str] = field(default_factory=dict)


def _clean(value) -> str:
    return (value or "").strip()


def _clean_cons(value) -> str:
    cons = _clean(value)
    plain = " ".join(re.sub(r"[^\w\s]", " ", cons.lower().replace("ё", "е")).split())
    return "" if plain in NO_CONS else cons


def _wildberries_photos(links) -> dict[str, str]:
    # Адрес вида https://<cdn>/<uuid>/fs.webp: сервер раздачи может смениться, uuid — нет.
    urls = [link["fullSize"] for link in links or [] if link.get("fullSize")]
    return {urlparse(url).path.strip("/").split("/")[0]: url for url in urls}


def _avito_photos(images) -> dict[str, str]:
    # Адреса подписаны и меняются, поэтому фото различаем по номеру.
    photos = {}
    for image in images or []:
        sizes = [size for size in image.get("sizes") or [] if size.get("url")]
        if sizes:
            photos[str(image["number"])] = max(sizes, key=lambda size: int(size["size"].split("x")[0]))["url"]
    return photos


def wildberries_reviews() -> list[SourceReview]:
    products = dict(WBData.objects.exclude(wb_id=None).values_list("wb_id", "product_id"))
    reviews = []
    for item in FeedbacksWB().get_all():
        # Покупатель дополнил отзыв: у дополнения свои оценка и текст, старая версия больше не действует.
        if item.get("childFeedbackId"):
            continue
        details = item["productDetails"]
        reviews.append(SourceReview(
            external_id=str(item["id"]),
            rating=int(item["productValuation"]),
            posted_at=parse_datetime(item["createdDate"]),
            product_id=products.get(details["nmId"]),
            product_title=_clean(details.get("productName")),
            text=_clean(item.get("text")),
            pros=_clean(item.get("pros")),
            cons=_clean_cons(item.get("cons")),
            photos=_wildberries_photos(item.get("photoLinks")),
        ))
    return reviews


def _normalized(title) -> str:
    return re.sub(r"\W+", "", title.lower().replace("ё", "е"))


def _avito_products(items: Iterable[dict], codes: dict[str, str]) -> dict[str, int]:
    """Номер объявления → товар: по коду 1С, для старых объявлений — по единственному подходящему названию."""
    by_code = dict(Product.objects.filter(code_1C__in=codes.values()).values_list("code_1C", "pk"))
    found, rest = {}, {}
    for item in items:
        item_id = str(item["id"])
        if codes.get(item_id) in by_code:
            found[item_id] = by_code[codes[item_id]]
        elif title := _normalized(item.get("title") or ""):
            rest[item_id] = title
    if rest:
        names = [(_normalized(name), pk) for pk, name in Product.objects.values_list("pk", "name")]
        for item_id, title in rest.items():
            # Авито обрезает заголовок до 50 знаков, поэтому сравниваем начало названия.
            matches = [pk for name, pk in names if name.startswith(title)]
            if len(matches) == 1:
                found[item_id] = matches[0]
    return found


def avito_reviews() -> list[SourceReview]:
    client = AvitoExchange()
    # Несостоявшаяся сделка — отзыв о переговорах, а не о товаре.
    raw = [review for review in client.get_reviews() if review["stage"] == "done"]
    items = {str(review["item"]["id"]): review["item"] for review in raw if review.get("item")}
    products = _avito_products(items.values(), client.get_ad_ids(list(items)))
    return [
        SourceReview(
            external_id=str(review["id"]),
            rating=int(review["score"]),
            posted_at=datetime.fromtimestamp(review["createdAt"], UTC),
            product_id=products.get(str((review.get("item") or {}).get("id"))),
            product_title=_clean((review.get("item") or {}).get("title")),
            text=_clean(review.get("text")),
            photos=_avito_photos(review.get("images")),
        )
        for review in raw
    ]


SOURCES = {Review.WILDBERRIES: wildberries_reviews, Review.AVITO: avito_reviews}
