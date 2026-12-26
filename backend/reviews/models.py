import re
import uuid
from functools import partial

from django.db import models, transaction
from django.db.models.functions import Length, Trim
from django.db.models.signals import post_delete
from django.dispatch import receiver

MIN_RATING = 4
BEST_RATING = 5
BEST_TEXT_LENGTH = 40
# Пятёрка, но не для витрины: плёнку ещё не клеили или в тексте есть претензия. Такие отзывы остаются в карточке.
NOT_BEST_TEXT = (
    r"ещ[её] не |пока не |не клеил|не наклеил|не устан[ао]в|позже|потом |не доход|не дош|валяется|посмотр|не успел|возврат|ждать"
    r"|сложн|трудн|пузыр|подрез|не подош|не подход|не совпа|не хвата|тонковат|к сожалению|минус|дорог|топорщ|морщ"
)


class ReviewQuerySet(models.QuerySet):
    def shown(self):
        """То, что видит покупатель: опубликованные отзывы с оценкой 4 и 5."""
        return self.filter(status=Review.PUBLISHED, rating__gte=MIN_RATING)

    def with_photos(self):
        """Фото, видимые покупателю, — в site_photos."""
        return self.prefetch_related(models.Prefetch(
            "photos", queryset=ReviewPhoto.objects.filter(is_hidden=False), to_attr="site_photos",
        ))

    def best(self):
        """Для главной: только пятёрки с содержательным текстом и без указанных недостатков."""
        return self.shown().annotate(text_length=Length(Trim("text"))).filter(
            rating=BEST_RATING, cons="", text_length__gte=BEST_TEXT_LENGTH,
        ).exclude(text__iregex=NOT_BEST_TEXT)


class Review(models.Model):
    """Отзыв с площадки. Имя и фото покупателя не храним: на сайте их не показываем."""

    WILDBERRIES = "wb"
    AVITO = "avito"
    SOURCES = [(WILDBERRIES, "Wildberries"), (AVITO, "Авито")]

    PUBLISHED = "published"
    CHECK = "check"
    HIDDEN = "hidden"
    STATUSES = [(PUBLISHED, "Опубликован"), (CHECK, "Ждёт проверки"), (HIDDEN, "Скрыт")]

    source = models.CharField("Площадка", max_length=10, choices=SOURCES)
    external_id = models.CharField("Номер на площадке", max_length=64)
    product = models.ForeignKey(
        "catalog.Product", on_delete=models.SET_NULL, null=True, blank=True, related_name="reviews",
        verbose_name="Товар",
    )
    product_title = models.CharField("Название на площадке", max_length=500, blank=True, default="")
    rating = models.PositiveSmallIntegerField("Оценка")
    text = models.TextField("Текст", blank=True, default="")
    pros = models.TextField("Достоинства", blank=True, default="")
    cons = models.TextField("Недостатки", blank=True, default="")
    posted_at = models.DateTimeField("Дата отзыва")
    status = models.CharField(
        "На сайте", max_length=10, choices=STATUSES, default=PUBLISHED,
        help_text="Покупатели видят только опубликованные отзывы с оценкой 4 и 5.",
    )
    created_at = models.DateTimeField("Загружен", auto_now_add=True)

    objects = ReviewQuerySet.as_manager()

    class Meta:
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"
        ordering = ["-posted_at", "-pk"]
        constraints = [models.UniqueConstraint(fields=["source", "external_id"], name="unique_review_per_source")]
        indexes = [models.Index(fields=["status", "rating"], name="review_status_rating")]

    def __str__(self):
        return f"{self.get_source_display()}, {self.rating}: {(self.text or self.pros)[:60]}"


def photo_path(photo, filename):
    return f"reviews/{uuid.uuid4().hex}.jpg"


class ReviewPhoto(models.Model):
    """Копия фото из отзыва на нашем сервере: без EXIF, где у снимков с телефона лежат координаты."""

    review = models.ForeignKey(Review, on_delete=models.CASCADE, related_name="photos", verbose_name="Отзыв")
    source_key = models.CharField("Номер на площадке", max_length=100)
    image = models.ImageField("Фото", upload_to=photo_path, max_length=255)
    order = models.PositiveSmallIntegerField("Порядок", default=0)
    is_hidden = models.BooleanField(
        "Скрыто", default=False, help_text="Скрытое фото не видно на сайте, и загрузка его не вернёт.",
    )
    created_at = models.DateTimeField("Загружено", auto_now_add=True)

    class Meta:
        verbose_name = "Фото из отзыва"
        verbose_name_plural = "Фото из отзывов"
        ordering = ["order", "pk"]
        constraints = [models.UniqueConstraint(fields=["review", "source_key"], name="unique_photo_per_review")]

    def __str__(self):
        return self.image.name


@receiver(post_delete, sender=ReviewPhoto)
def delete_photo_file(sender, instance, **kwargs):
    # Сигнал, а не delete(): при удалении отзыва фото удаляются каскадом.
    file = instance.image
    if file and re.fullmatch(r"reviews/[0-9a-f]{32}\.jpg", file.name):
        transaction.on_commit(partial(file.storage.delete, file.name), using=kwargs["using"])
