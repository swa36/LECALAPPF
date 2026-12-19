import os
from django.db import models, router, transaction
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator
from django.db.models.signals import post_delete, post_save, pre_save
from django.dispatch import receiver
from mptt.fields import TreeForeignKey
from mptt.models import MPTTModel


# Create your models here.

class Category(MPTTModel):
    uuid_1C = models.UUIDField(unique=True)
    name = models.TextField(verbose_name='Название')
    parent = TreeForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='children',
                            db_index=True, verbose_name='Родительская категория')
    video_instruction_url = models.URLField(
        verbose_name='Ссылка на видеоинструкцию',
        null=True,
        blank=True
    )
    file = models.FilePathField(max_length=255, path='media/video', null=True, blank=True,
                                verbose_name='Видео инструкции')
    slug = models.SlugField(max_length=160, blank=True, default='')
    slug_path = models.CharField(max_length=500, null=True, blank=True, unique=True)
    show_on_site = models.BooleanField(default=True, verbose_name='Показывать на сайте')


    class MPTTMeta:
        order_insertion_by = ['name']

    class Meta:
        ordering = ['name']
        verbose_name = 'Категория'
        verbose_name_plural = 'Категории'


    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        from .site_slugs import category_slug

        update_fields = kwargs.get('update_fields')
        if update_fields is None or {'parent', 'parent_id', 'slug'}.intersection(update_fields):
            siblings = type(self).objects.filter(parent_id=self.parent_id, slug=self.slug)
            if not self.slug or siblings.exclude(pk=self.pk).exists():
                self.slug = category_slug(self)
            if self.parent_id is None:
                self.slug_path = self.slug
            else:
                parent_path = self.parent.slug_path
                self.slug_path = f'{parent_path}/{self.slug}' if parent_path else None
            if update_fields is not None:
                kwargs['update_fields'] = set(update_fields) | {'slug', 'slug_path'}
            if self.slug_path:
                using = kwargs.get('using') or router.db_for_write(type(self), instance=self)
                with transaction.atomic(using=using):
                    # После переноса ветки этот путь ещё может храниться у её потомка.
                    occupied = type(self).objects.using(using).filter(slug_path=self.slug_path).exclude(pk=self.pk)
                    occupied.update(slug_path=None)
                    return super().save(*args, **kwargs)
        return super().save(*args, **kwargs)


MAX_CATEGORY_DOCUMENT_SIZE = 20 * 1024 * 1024


def validate_category_document_size(file):
    if file.size > MAX_CATEGORY_DOCUMENT_SIZE:
        raise ValidationError('Файл больше 20 МБ.')


def category_document_path(instance, filename):
    return f'category_docs/{instance.category_id}/{filename}'


class CategoryDocument(models.Model):
    """Файл инструкции раздела: показывается во всех товарах раздела и его подразделов без своих файлов."""
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='documents',
                                 verbose_name='Раздел')
    file = models.FileField(
        upload_to=category_document_path, max_length=255, verbose_name='Файл',
        validators=[FileExtensionValidator(['pdf', 'doc', 'docx']), validate_category_document_size],
        help_text='PDF, DOC или DOCX, не больше 20 МБ.',
    )
    name = models.CharField(max_length=255, blank=True, verbose_name='Название',
                            help_text='Если пусто — имя файла без расширения.')
    order = models.PositiveIntegerField(default=100, verbose_name='Порядок')

    class Meta:
        ordering = ['order', 'pk']
        verbose_name = 'Файл инструкции'
        verbose_name_plural = 'Файлы инструкций'

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        # Хранилище меняет имя файла (пробелы → «_», суффикс при совпадении): название берём до него.
        if not self.name.strip() and self.file and not self.file._committed:
            self.name = os.path.splitext(os.path.basename(self.file.name))[0]
        super().save(*args, **kwargs)

    @property
    def title(self):
        return self.name.strip() or os.path.splitext(os.path.basename(self.file.name))[0]


@receiver(pre_save, sender=CategoryDocument)
def _delete_replaced_category_document(sender, instance, **kwargs):
    if not instance.pk:
        return
    old = sender.objects.filter(pk=instance.pk).values_list('file', flat=True).first()
    if old and old != instance.file.name:
        instance.file.storage.delete(old)


@receiver(post_delete, sender=CategoryDocument)
def _delete_category_document_file(sender, instance, **kwargs):
    if instance.file:
        instance.file.storage.delete(instance.file.name)


class Zone(models.Model):
    """Зона оклейки — куда клеится плёнка (справочник 1С «Зоны оклейки»)."""
    uuid_1C = models.UUIDField(unique=True, verbose_name='UUID 1С')
    name = models.CharField(max_length=150, verbose_name='Название для сайта')
    order = models.PositiveIntegerField(default=1000, verbose_name='Порядок')
    slug = models.SlugField(max_length=160, unique=True)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = 'Зона оклейки'
        verbose_name_plural = 'Зоны оклейки'

    def __str__(self):
        return self.name


class Product(models.Model):
    uuid_1C = models.UUIDField(unique=True, editable=False, verbose_name='UUUID 1C')
    main_img_uuid = models.UUIDField(null=True, editable=False, verbose_name='UUUID main img')
    article_1C = models.CharField(max_length=255, verbose_name='Артикл 1С')
    code_1C = models.CharField(max_length=255, verbose_name='Код 1С', unique=True,)
    data_version = models.CharField(max_length=64, verbose_name='DataVersion')
    name = models.TextField(verbose_name='Наименование товара')
    description = models.TextField(verbose_name='Описание товара')
    stock = models.PositiveIntegerField(verbose_name='Остаток', default=0)
    is_archive = models.BooleanField(default=False, db_index=True,
                                     verbose_name='Архив (нет в выгрузке 1С)')
    created_at = models.DateTimeField(auto_now_add=True, null=True, db_index=True)
    category = TreeForeignKey(Category, null=True, on_delete=models.PROTECT, related_name='category',
                              verbose_name='Категория')
    zones = models.ManyToManyField(Zone, blank=True, related_name='products', verbose_name='Зоны оклейки')
    site_name_template = models.TextField(blank=True, default='',
                                          verbose_name='Шаблон наименования для сайта')
    slug = models.SlugField(max_length=100, null=True, blank=True, unique=True)



    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        from .site_slugs import product_slug

        update_fields = kwargs.get('update_fields')
        if not self.slug and (update_fields is None or update_fields):
            self.slug = product_slug(self)
            if update_fields is not None:
                kwargs['update_fields'] = set(update_fields) | {'slug'}
        return super().save(*args, **kwargs)

    class Meta:
        verbose_name = 'Товар'
        verbose_name_plural = 'Товары'

class NameAdditionalAttributes(models.Model):
    uuid_1C = models.UUIDField(unique=True, editable=False, verbose_name='UUID class_1C')
    name_attribute = models.CharField(max_length=50, verbose_name='Название атрибута')
    slug_name = models.CharField(max_length=50, verbose_name='suffix', null=True, unique=True)
    show_on_site = models.BooleanField(default=False, verbose_name='Показывать в карточке на сайте')

    def __str__(self):
        return self.name_attribute


class ValueAdditionalAttributes(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='additional_attributes', null=True)
    attribute_name = models.ForeignKey(NameAdditionalAttributes, on_delete=models.CASCADE, null=True)
    value_attribute = models.TextField( verbose_name='Значение атрибута')

    def __str__(self):
        return f"{self.attribute_name.name_attribute}: {self.value_attribute}"


class TypePrices(models.Model):
    uuid_1C = models.UUIDField(unique=True, editable=False, verbose_name='UUID class_1C')
    type_price = models.CharField(max_length=50, verbose_name='Тип цены')
    suffix = models.CharField(max_length=50, verbose_name='Навзание полей в Prices')


class Prices(models.Model):
    product = models.OneToOneField('Product', on_delete=models.CASCADE, related_name='prices', verbose_name='Товар')
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Закупочная цена')
    wholesale_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Оптовая цена')
    wholesale_price_2 = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Оптовая цена 2')
    wholesale_price_3 = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Оптовая цена 3')
    retail_price = models.DecimalField(max_digits=10, decimal_places=2, default=0, verbose_name='Розничная цена')

    def __str__(self):
        return f"Цены для {self.product.name}"

def image_upload_path(instance, filename):
    # Гарантированно получаем артикул — продукт обязателен
    code_1C = instance.product.code_1C
    return f"img/{code_1C}/{filename}"  # например: img/ABC123/main.jpg или img/ABC123/1.jpg


class Images(models.Model):
    product = models.ForeignKey(
        'Product',
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name='Продукт'
    )
    main = models.BooleanField(default=False, verbose_name='Главное изображение')
    image = models.ImageField(upload_to=image_upload_path, verbose_name='Изображение')
    filename  = models.CharField(                     # 🆕 новое поле
        max_length=255,
        db_index=True,
        verbose_name='Имя файла (без пути)',
        default=''
    )
    # Файл хранится пережатым (catalog/image_compress.py): сменились ли фото
    # в 1С, видно по отпечатку оригинала. Пусто — у старых строк, сравнение по файлу.
    source_hash = models.CharField(max_length=64, blank=True, default='',
                                   verbose_name='SHA-256 оригинала из 1С')

    class Meta:
        # чтобы у одного продукта не было дубликатов по имени файла
        unique_together = ('product', 'filename')
        verbose_name = 'Изображение'
        verbose_name_plural = 'Изображения'

    def __str__(self):
        return f"{self.product.article_1C} | {'main' if self.main else os.path.basename(self.image.name)}"



class MarkUpItems(models.Model):
    wildberries_mark_up = models.IntegerField(default=12, verbose_name='Наценка ВБ')
    ozon_mark_up = models.IntegerField(default=12, verbose_name='Наценка ОЗОН')
    yandex_mark_up = models.IntegerField(default=0, verbose_name='Наценка Yandex')
    avito_mark_up = models.IntegerField(default=0, verbose_name='Наценка Авито')
    aliexpress_mark_up = models.IntegerField(default=0, verbose_name='Наценка Али')

    def clean(self):
        if not self.pk and MarkUpItems.objects.exists():
            raise ValidationError("Можно создать только одну запись наценки.")

    def __str__(self):
        return "Процент наценки"

    class Meta:
        verbose_name = 'Наценка'
        verbose_name_plural = 'Наценки'


@receiver(pre_save, sender=Category)
def _remember_category_video_change(sender, instance, **kwargs):
    # Видео есть у десятка категорий, поэтому лишний запрос только у них, а не на
    # каждое сохранение категории при обмене с 1С.
    if not instance.file:
        instance._video_changed = False
        return
    old = sender.objects.filter(pk=instance.pk).values_list('file', flat=True).first() if instance.pk else None
    instance._video_changed = old != instance.file


@receiver(post_save, sender=Category)
def _prepare_changed_category_video(sender, instance, **kwargs):
    if getattr(instance, '_video_changed', False):
        from catalog.tasks import prepare_category_videos
        transaction.on_commit(prepare_category_videos.delay)
