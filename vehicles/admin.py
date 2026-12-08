from django.contrib import admin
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


class GenerationImageInline(ReadOnlyInline):
    model = GenerationImage
    fields = ['order', 'is_main', 'version', 'preview']
    readonly_fields = fields

    def preview(self, obj):
        return preview(obj)


class ApplicabilityImageInline(GenerationImageInline):
    model = ApplicabilityImage


@admin.register(Make)
class MakeAdmin(admin.ModelAdmin):
    list_display = ['name', 'avito_id', 'slug', 'sort_order']
    list_editable = ['sort_order']
    search_fields = ['name']
    fields = ['name', 'avito_id', 'slug', 'logo', 'sort_order']
    readonly_fields = ['name', 'avito_id', 'slug']

    def has_add_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(CarModel)
class CarModelAdmin(ReadOnlyAdmin):
    list_display = ['name', 'make', 'avito_id', 'slug']
    list_filter = ['make']
    search_fields = ['name', 'make__name']


@admin.register(Generation)
class GenerationAdmin(ReadOnlyAdmin):
    list_display = ['__str__', 'year_from', 'year_to', 'in_production', 'avito_id']
    list_filter = ['in_production', 'car_model__make']
    search_fields = ['name', 'car_model__name', 'car_model__make__name']
    inlines = [GenerationImageInline]


@admin.register(Applicability)
class ApplicabilityAdmin(ReadOnlyAdmin):
    list_display = ['site_name', 'product', 'generation']
    search_fields = ['site_name', 'product__article_1C', 'product__name']
    inlines = [ApplicabilityImageInline]
