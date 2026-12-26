from django.db import models
from django.db.models.functions import Length, Trim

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
