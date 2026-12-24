import re
import uuid
from functools import partial

from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver


class ArticleQuerySet(models.QuerySet):
    def published(self):
        return self.filter(status=Article.PUBLISHED)


class Article(models.Model):
    """Статья магазина.

    Поля title…car_models — живая версия, её видят покупатели. Правки копятся в draft и попадают
    в живую версию только при публикации (blog.publishing): автосохранение не должно показывать
    недописанный текст.
    """

    DRAFT = "draft"
    PUBLISHED = "published"
    STATUSES = [(DRAFT, "Черновик"), (PUBLISHED, "Опубликовано")]

    title = models.CharField("Заголовок", max_length=255, blank=True, default="")
    # Появляется при первой публикации и больше не меняется: на адрес уже могут ссылаться.
    # Пустой slug — статья ни разу не публиковалась.
    slug = models.SlugField("Адрес", max_length=200, unique=True, null=True, blank=True)
    description = models.CharField("Краткое описание", max_length=300, blank=True, default="")
    cover = models.ForeignKey(
        "ArticleImage", on_delete=models.SET_NULL, null=True, blank=True, related_name="+", verbose_name="Обложка",
    )
    blocks = models.JSONField("Содержимое", default=list, blank=True)
    for_all = models.BooleanField("Показывать во всех карточках", default=False)
    makes = models.ManyToManyField("vehicles.Make", blank=True, related_name="blog_articles", verbose_name="Марки")
    car_models = models.ManyToManyField(
        "vehicles.CarModel", blank=True, related_name="blog_articles", verbose_name="Модели",
    )
    generations = models.ManyToManyField(
        "vehicles.Generation", blank=True, related_name="blog_articles", verbose_name="Поколения",
    )
    categories = models.ManyToManyField(
        "catalog.Category", blank=True, related_name="blog_articles", verbose_name="Виды лекал",
    )
    draft = models.JSONField("Неопубликованные правки", null=True, blank=True)
    revision = models.PositiveIntegerField("Номер правки", default=0)
    status = models.CharField("Статус", max_length=10, choices=STATUSES, default=DRAFT, db_index=True)
    published_at = models.DateTimeField("Дата публикации", null=True, blank=True, db_index=True)
    # Дата последней публикации правок — для поисковиков. updated_at не годится: его двигает автосохранение.
    modified_at = models.DateTimeField("Текст обновлён", null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="Автор",
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        verbose_name="Последним правил",
    )
    created_at = models.DateTimeField("Создана", auto_now_add=True)
    updated_at = models.DateTimeField("Изменена", auto_now=True)

    objects = ArticleQuerySet.as_manager()

    class Meta:
        verbose_name = "Статья"
        verbose_name_plural = "Статьи"
        ordering = ["-published_at", "-id"]
        permissions = [("manage_articles", "Может писать и публиковать статьи")]

    def __str__(self):
        return self.working_title or "Без заголовка"

    @property
    def working_title(self):
        return (self.draft or {}).get("title") or self.title


def image_path(instance, filename):
    # Имя с телефона («IMG_0001.jpg») не уникально и ничего не значит.
    return f"blog/{instance.article_id}/{uuid.uuid4().hex}.jpg"


class ArticleImage(models.Model):
    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="images", verbose_name="Статья")
    image = models.ImageField("Фото", upload_to=image_path, max_length=255)
    width = models.PositiveIntegerField("Ширина")
    height = models.PositiveIntegerField("Высота")
    created_at = models.DateTimeField("Загружено", auto_now_add=True)

    class Meta:
        verbose_name = "Фото статьи"
        verbose_name_plural = "Фото статей"
        ordering = ["id"]

    def __str__(self):
        return self.image.name


@receiver(post_delete, sender=ArticleImage)
def delete_image_file(sender, instance, **kwargs):
    # Сигнал, а не delete(): при удалении статьи фото удаляются каскадом.
    file = instance.image
    if file and re.fullmatch(rf"blog/{instance.article_id}/[0-9a-f]{{32}}\.jpg", file.name):
        transaction.on_commit(partial(file.storage.delete, file.name), using=kwargs["using"])


class ArticleItem(models.Model):
    """Товар опубликованной статьи: выбран в «Где показывать» (pinned) или вставлен в текст (in_text)."""

    article = models.ForeignKey(Article, on_delete=models.CASCADE, related_name="items", verbose_name="Статья")
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.CASCADE, related_name="blog_items", verbose_name="Товар",
    )
    pinned = models.BooleanField("Выбран", default=False)
    in_text = models.BooleanField("Вставлен в текст", default=False)
    position = models.PositiveIntegerField("Порядок", default=0)

    class Meta:
        verbose_name = "Товар статьи"
        verbose_name_plural = "Товары статьи"
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["article", "product"], name="uniq_blog_article_product")]
