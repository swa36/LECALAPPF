from django.db import models


class StaticPage(models.Model):
    slug = models.SlugField("Адрес", unique=True)
    title = models.CharField("Заголовок", max_length=255)
    content = models.TextField("Содержимое (HTML)")
    meta_description = models.CharField("Метаописание", max_length=300, blank=True)
    is_published = models.BooleanField("Опубликована", default=True)
    show_in_menu = models.BooleanField("Показывать в меню", default=False)
    menu_order = models.PositiveIntegerField("Порядок в меню", default=100)
    updated_at = models.DateTimeField("Дата обновления", auto_now=True)

    class Meta:
        verbose_name = "Информационная страница"
        verbose_name_plural = "Информационные страницы"
        ordering = ["menu_order", "title"]

    def __str__(self):
        return self.title


class Banner(models.Model):
    title = models.CharField("Заголовок", max_length=150)
    subtitle = models.CharField("Подзаголовок", max_length=300, blank=True)
    image = models.ImageField("Изображение", upload_to="pages/banners/")
    link = models.CharField("Ссылка", max_length=300, blank=True)
    order = models.PositiveIntegerField("Порядок", default=100)
    is_active = models.BooleanField("Активен", default=True)

    class Meta:
        verbose_name = "Баннер"
        verbose_name_plural = "Баннеры"
        ordering = ["order", "pk"]

    def __str__(self):
        return self.title


class SiteSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    production_time = models.CharField(
        "Срок изготовления", max_length=200, default="Изготавливаем под заказ",
    )

    class Meta:
        verbose_name = "Настройки витрины"
        verbose_name_plural = "Настройки витрины"
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="pages_site_settings_id_is_one")]

    def __str__(self):
        return self._meta.verbose_name

    @classmethod
    def load(cls):
        settings, _ = cls.objects.get_or_create(pk=1)
        return settings
