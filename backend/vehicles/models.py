from django.db import models

from vehicles.photos import make_photo_path, model_photo_path, prepare_photo

PHOTO_HELP = 'Фото машины для плиток на сайте. Сохраняется в WEBP, не больше 800 px по длинной стороне.'


class Make(models.Model):
    name = models.CharField(max_length=150, verbose_name='Название для сайта')
    avito_id = models.CharField(max_length=20, null=True, blank=True, unique=True, verbose_name='Код Авито')
    slug = models.SlugField(max_length=160, unique=True)
    logo = models.ImageField(upload_to='vehicles/makes/', null=True, blank=True, verbose_name='Логотип')
    photo = models.ImageField(upload_to=make_photo_path, max_length=255, blank=True,
                              verbose_name='Фото автомобиля', help_text=PHOTO_HELP)
    sort_order = models.PositiveIntegerField(default=1000, verbose_name='Порядок на главной')

    class Meta:
        ordering = ['sort_order', 'name']
        verbose_name = 'Марка'
        verbose_name_plural = 'Марки'

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        prepare_photo(self)
        super().save(*args, **kwargs)


class CarModel(models.Model):
    make = models.ForeignKey(Make, on_delete=models.PROTECT, related_name='car_models', verbose_name='Марка')
    name = models.CharField(max_length=150, verbose_name='Название для сайта')
    avito_id = models.CharField(max_length=20, null=True, blank=True, unique=True, verbose_name='Код Авито')
    slug = models.SlugField(max_length=160)
    photo = models.ImageField(upload_to=model_photo_path, max_length=255, blank=True,
                              verbose_name='Фото автомобиля', help_text=PHOTO_HELP)

    class Meta:
        ordering = ['make', 'name']
        constraints = [models.UniqueConstraint(fields=['make', 'slug'], name='uniq_car_model_slug_in_make')]
        verbose_name = 'Модель'
        verbose_name_plural = 'Модели'

    def __str__(self):
        return f'{self.make} {self.name}'

    def save(self, *args, **kwargs):
        prepare_photo(self)
        super().save(*args, **kwargs)


class Generation(models.Model):
    uuid_1C = models.UUIDField(unique=True, verbose_name='UUID 1С')
    car_model = models.ForeignKey(CarModel, on_delete=models.PROTECT, related_name='generations',
                                  verbose_name='Модель')
    name = models.CharField(max_length=150, blank=True, verbose_name='Название для сайта (без годов)')
    avito_id = models.CharField(max_length=20, null=True, blank=True, verbose_name='Код Авито')
    year_from = models.PositiveSmallIntegerField(verbose_name='Год с')
    year_to = models.PositiveSmallIntegerField(verbose_name='Год по')
    in_production = models.BooleanField(default=False, verbose_name='Выпускается')
    years = models.CharField(max_length=20, verbose_name='Годы для сайта')
    slug = models.SlugField(max_length=160)
    updated_at = models.DateTimeField('Дата изменения', auto_now=True)

    class Meta:
        ordering = ['car_model', '-year_from']
        constraints = [models.UniqueConstraint(fields=['car_model', 'slug'], name='uniq_generation_slug_in_model')]
        verbose_name = 'Поколение'
        verbose_name_plural = 'Поколения'

    def __str__(self):
        return f'{self.car_model} {self.name} ({self.years})'.replace('  ', ' ')


class Applicability(models.Model):
    """Связка «товар — поколение»: к какой машине подходит товар."""
    SOURCE_1C = '1c'
    SOURCE_AVITO = 'avito'
    SOURCE_CHOICES = [(SOURCE_1C, '1С'), (SOURCE_AVITO, 'Подбор по наименованию (каталог Авито)')]

    uuid_1C = models.UUIDField(unique=True, verbose_name='UUID 1С')
    product = models.ForeignKey('catalog.Product', on_delete=models.CASCADE, related_name='applicability',
                                verbose_name='Товар')
    generation = models.ForeignKey(Generation, on_delete=models.PROTECT, related_name='applicability',
                                   verbose_name='Поколение')
    site_name = models.TextField(verbose_name='Наименование на сайте')
    source = models.CharField(
        max_length=10, choices=SOURCE_CHOICES, default=SOURCE_1C, db_index=True, verbose_name='Откуда',
        help_text='Подбор по наименованию живёт, пока 1С не пришлёт машины этого товара.',
    )
    updated_at = models.DateTimeField('Дата изменения', auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['product', 'generation'], name='uniq_product_generation')]
        verbose_name = 'Применяемость'
        verbose_name_plural = 'Применяемость'

    def __str__(self):
        return self.site_name


def applicability_image_path(instance, filename):
    return f'vehicles/app/{instance.applicability.uuid_1C}/{instance.order}_{instance.file_uuid}.webp'


def generation_image_path(instance, filename):
    return f'vehicles/gen/{instance.generation.uuid_1C}/{instance.order}_{instance.file_uuid}.webp'


class OwnerImage(models.Model):
    file_uuid = models.UUIDField(verbose_name='UUID файла 1С')
    version = models.CharField(max_length=64, verbose_name='Версия файла')
    order = models.PositiveSmallIntegerField(default=1, verbose_name='Порядок')
    is_main = models.BooleanField(default=False, verbose_name='Главное')

    class Meta:
        abstract = True
        ordering = ['order']


class ApplicabilityImage(OwnerImage):
    applicability = models.ForeignKey(Applicability, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to=applicability_image_path, max_length=255)

    class Meta(OwnerImage.Meta):
        constraints = [models.UniqueConstraint(fields=['applicability', 'file_uuid'], name='uniq_app_image')]
        verbose_name = 'Фото связки'
        verbose_name_plural = 'Фото связки'


class GenerationImage(OwnerImage):
    generation = models.ForeignKey(Generation, on_delete=models.CASCADE, related_name='images')
    image = models.ImageField(upload_to=generation_image_path, max_length=255)

    class Meta(OwnerImage.Meta):
        constraints = [models.UniqueConstraint(fields=['generation', 'file_uuid'], name='uniq_gen_image')]
        verbose_name = 'Фото поколения'
        verbose_name_plural = 'Фото поколения'
