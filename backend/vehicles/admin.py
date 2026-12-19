from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .models import Applicability, ApplicabilityImage, CarModel, Generation, GenerationImage, Make


class ReadOnlyAdmin(admin.ModelAdmin):
    """Данные приходят из 1С: в админке только просмотр."""

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ReadOnlyInline(admin.TabularInline):
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


def preview(obj):
    return mark_safe(f'<img src="{obj.image.url}" width="120" />') if obj.image else '-'


class HasPhotoListFilter(admin.SimpleListFilter):
    title = 'Фото есть'
    parameter_name = 'has_photo'

    def lookups(self, request, model_admin):
        return [('yes', 'Да'), ('no', 'Нет')]

    def queryset(self, request, queryset):
        if self.value() == 'yes':
            return queryset.exclude(photo='')
        if self.value() == 'no':
            return queryset.filter(photo='')
        return queryset


class VehiclePhotoAdminMixin:
    """Колонка и фильтр «Фото есть», превью загруженного фото."""

    @admin.display(boolean=True, description='Фото есть')
    def has_photo(self, obj):
        return bool(obj.photo)

    @admin.display(description='Превью фото')
    def photo_preview(self, obj):
        if not obj.photo:
            return '-'
        return format_html('<img src="{}" style="max-width:320px;max-height:180px;border-radius:6px" />', obj.photo.url)


class GenerationImageInline(ReadOnlyInline):
    model = GenerationImage
    fields = ['order', 'is_main', 'version', 'preview']
    readonly_fields = fields

    def preview(self, obj):
        return preview(obj)


class ApplicabilityImageInline(GenerationImageInline):
    model = ApplicabilityImage


@admin.register(Make)
class MakeAdmin(VehiclePhotoAdminMixin, admin.ModelAdmin):
    list_display = ['name', 'avito_id', 'slug', 'has_photo', 'sort_order']
    list_editable = ['sort_order']
    list_filter = [HasPhotoListFilter]
    search_fields = ['name']
    fields = ['name', 'avito_id', 'slug', 'logo', 'photo', 'photo_preview', 'sort_order']
    readonly_fields = ['name', 'avito_id', 'slug', 'photo_preview']

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CarModel)
class CarModelAdmin(VehiclePhotoAdminMixin, admin.ModelAdmin):
    """Модели приходят из 1С; владелец меняет только фото машины."""
    list_display = ['name', 'make', 'avito_id', 'slug', 'has_photo']
    list_filter = [HasPhotoListFilter, 'make']
    list_select_related = ['make']
    search_fields = ['name', 'make__name']
    fields = ['make', 'name', 'avito_id', 'slug', 'photo', 'photo_preview']
    readonly_fields = ['make', 'name', 'avito_id', 'slug', 'photo_preview']

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Generation)
class GenerationAdmin(ReadOnlyAdmin):
    list_display = ['__str__', 'year_from', 'year_to', 'in_production', 'avito_id']
    list_filter = ['in_production', 'car_model__make']
    search_fields = ['name', 'car_model__name', 'car_model__make__name']
    inlines = [GenerationImageInline]


@admin.register(Applicability)
class ApplicabilityAdmin(ReadOnlyAdmin):
    list_display = ['site_name', 'product', 'generation', 'source']
    list_filter = ['source']
    search_fields = ['site_name', 'product__article_1C', 'product__name']
    inlines = [ApplicabilityImageInline]
