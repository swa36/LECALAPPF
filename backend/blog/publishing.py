"""Рабочая копия статьи и её публикация.

Автосохранение пишет в Article.draft, живые поля меняет только publish(). revision растёт с каждой
записью: по ней видно, что статью успели изменить в другой вкладке.
"""

from django.db import transaction
from django.utils import timezone

from blog import blocks as block_rules
from blog.models import Article, ArticleItem
from catalog.models import Product
from vehicles.slugs import unique_slug

RELATIONS = ("makes", "car_models", "generations", "categories")
MAX_ITEMS = 200
SLUG_LIMIT = 80
# /blog/editor/ занят редактором.
RESERVED_SLUG = "editor"


class RevisionConflict(Exception):
    def __init__(self, revision):
        super().__init__("Статью уже изменили в другой вкладке.")
        self.revision = revision


class DraftError(ValueError):
    """errors — сообщения по полям: title, cover, blocks, products, status."""

    def __init__(self, errors):
        super().__init__("; ".join(errors.values()))
        self.errors = errors


def live_copy(article):
    """Опубликованная версия в том же виде, что и черновик."""
    return {
        "title": article.title,
        "description": article.description,
        "cover": article.cover_id,
        "blocks": article.blocks,
        "for_all": article.for_all,
        **{key: sorted(getattr(article, key).order_by().values_list("pk", flat=True)) for key in RELATIONS},
        "products": list(article.items.filter(pinned=True).values_list("product_id", flat=True)),
    }


def working_copy(article):
    """То, что видит редактор: правки, а без них — живая версия."""
    return article.draft if article.draft is not None else live_copy(article)


def _existing(model, value):
    ids = list(dict.fromkeys(pk for pk in value if block_rules.is_id(pk))) if isinstance(value, list) else []
    existing = set(model.objects.filter(pk__in=ids).values_list("pk", flat=True))
    return [pk for pk in ids if pk in existing]


def _clean(article, data):
    images = set(article.images.values_list("pk", flat=True))
    clean = {}
    if "title" in data:
        clean["title"] = block_rules.plain(data["title"], 255)
    if "description" in data:
        clean["description"] = block_rules.plain(data["description"], 300)
    if "cover" in data:
        cover = data["cover"]
        clean["cover"] = cover if block_rules.is_id(cover) and cover in images else None
    if "blocks" in data:
        try:
            clean["blocks"] = block_rules.clean_blocks(data["blocks"], images)
        except block_rules.BlocksError as error:
            raise DraftError({"blocks": str(error)}) from error
    if "for_all" in data:
        clean["for_all"] = data["for_all"] is True
    for key in RELATIONS:
        if key in data:
            clean[key] = sorted(_existing(getattr(article, key).model, data[key]))
    if "products" in data:
        clean["products"] = _existing(Product, data["products"])
    return clean


def _locked(article_id):
    return Article.objects.select_for_update().get(pk=article_id)


def _check(article, revision):
    if article.revision != revision:
        raise RevisionConflict(article.revision)


def _save(article, user):
    article.revision += 1
    article.updated_by = user
    article.save()
    return article


@transaction.atomic
def delete_draft(article_id, revision):
    article = _locked(article_id)
    _check(article, revision)
    if article.slug:
        raise DraftError({"status": "Статья уже публиковалась. Удалить её можно в админке."})
    article.delete()


@transaction.atomic
def save_draft(article_id, data, revision, user):
    article = _locked(article_id)
    current = working_copy(article)
    updated = {**current, **_clean(article, data)}
    if updated == current:
        # Повтор после обрыва сети: первая попытка дошла, ответ потерялся.
        return article
    _check(article, revision)
    article.draft = updated
    if article.created_by_id is None:
        article.created_by = user
    return _save(article, user)


def _publish_errors(copy):
    errors = {}
    if not copy["title"]:
        errors["title"] = "Добавьте заголовок."
    if not copy["cover"]:
        errors["cover"] = "Добавьте обложку."
    if not any(block["type"] in ("paragraph", "list") for block in copy["blocks"]):
        errors["blocks"] = "Напишите текст статьи."
    if len({*copy["products"], *block_rules.product_ids(copy["blocks"])}) > MAX_ITEMS:
        errors["products"] = f"В статье больше {MAX_ITEMS} товаров. Уберите лишние."
    return errors


def make_slug(title, article_id):
    if not any(char.isalnum() for char in title):
        title = f"statya-{article_id}"
    slug = unique_slug(Article, title, max_length=SLUG_LIMIT)
    if slug == RESERVED_SLUG:
        slug = unique_slug(Article, f"statya-{slug}", max_length=SLUG_LIMIT)
    return slug


@transaction.atomic
def publish(article_id, revision, user):
    article = _locked(article_id)
    _check(article, revision)
    # Обмен с 1С мог удалить связи после последней записи.
    copy = _clean(article, working_copy(article))
    in_text = set(_existing(Product, block_rules.product_ids(copy["blocks"])))
    copy["blocks"] = [
        block for block in copy["blocks"] if block["type"] != "product" or block["data"]["id"] in in_text
    ]
    errors = _publish_errors(copy)
    if errors:
        raise DraftError(errors)

    now = timezone.now()
    article.title = copy["title"]
    article.description = copy["description"]
    article.cover_id = copy["cover"]
    article.blocks = copy["blocks"]
    article.for_all = copy["for_all"]
    for key in RELATIONS:
        getattr(article, key).set(copy[key])

    pinned = copy["products"]
    article.items.all().delete()
    ArticleItem.objects.bulk_create([
        ArticleItem(article=article, product_id=pk, position=index, pinned=pk in pinned, in_text=pk in in_text)
        for index, pk in enumerate(dict.fromkeys([*pinned, *block_rules.product_ids(copy["blocks"])]))
    ])

    if not article.slug:
        article.slug = make_slug(article.title, article.pk)
    if article.draft is not None or article.modified_at is None:
        article.modified_at = now
    article.published_at = article.published_at or now
    article.draft = None
    article.status = Article.PUBLISHED
    return _save(article, user)


@transaction.atomic
def unpublish(article_id, revision, user):
    article = _locked(article_id)
    _check(article, revision)
    article.status = Article.DRAFT
    return _save(article, user)


@transaction.atomic
def discard(article_id, revision, user):
    """Отбрасывает правки и возвращает последнюю опубликованную версию."""
    article = _locked(article_id)
    _check(article, revision)
    if not article.slug:
        raise DraftError({"status": "Статья ещё не публиковалась: возвращаться не к чему."})
    article.draft = None
    return _save(article, user)
