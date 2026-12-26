from django.contrib import admin
from django.utils.html import format_html

from reviews.models import Review, ReviewPhoto


def photo_preview(photo, size):
    return format_html(
        '<a href="{0}" target="_blank" rel="noopener"><img src="{0}" alt="" loading="lazy" '
        'style="max-width:{1}px;max-height:{1}px"></a>', photo.image.url, size,
    )


class ReviewPhotoInline(admin.TabularInline):
    model = ReviewPhoto
    fields = ("preview", "is_hidden")
    readonly_fields = ("preview",)
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    @admin.display(description="Фото")
    def preview(self, photo):
        return photo_preview(photo, 200)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Отзывы приходят с площадок, здесь меняют только показ на сайте."""

    list_display = ("posted_at", "source", "rating", "excerpt", "product", "status")
    list_display_links = ("posted_at", "excerpt")
    list_filter = ("status", "source", "rating")
    search_fields = ("text", "pros", "cons", "product__name", "product__article_1C")
    list_select_related = ("product",)
    actions = ("publish", "hide")
    inlines = (ReviewPhotoInline,)
    fields = (
        "status", "source", "rating", "posted_at", "product", "product_title", "text", "pros", "cons",
        "external_id", "created_at",
    )
    readonly_fields = fields[1:]

    def has_add_permission(self, request):
        return False

    # Удалённый отзыв вернулся бы со следующей загрузкой: чтобы убрать с сайта, его скрывают.
    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Отзыв")
    def excerpt(self, review):
        text = review.text or review.pros or review.cons
        return text if len(text) <= 120 else f"{text[:120]}…"

    @admin.action(description="Опубликовать", permissions=["change"])
    def publish(self, request, queryset):
        self.message_user(request, f"Опубликовано: {queryset.update(status=Review.PUBLISHED)}")

    @admin.action(description="Скрыть с сайта", permissions=["change"])
    def hide(self, request, queryset):
        self.message_user(request, f"Скрыто: {queryset.update(status=Review.HIDDEN)}")


@admin.register(ReviewPhoto)
class ReviewPhotoAdmin(admin.ModelAdmin):
    """Все фото одним списком: быстро найти и скрыть неудачное."""

    list_display = ("preview", "review", "is_hidden", "created_at")
    list_editable = ("is_hidden",)
    list_filter = ("is_hidden", "review__source")
    list_select_related = ("review",)
    ordering = ("-pk",)
    actions = ("hide",)
    fields = ("preview", "is_hidden", "review", "created_at")
    readonly_fields = ("preview", "review", "created_at")

    def has_add_permission(self, request):
        return False

    # Удалённое фото вернулось бы со следующей загрузкой: чтобы убрать с сайта, его скрывают.
    def has_delete_permission(self, request, obj=None):
        return False

    @admin.display(description="Фото")
    def preview(self, photo):
        return photo_preview(photo, 160)

    @admin.action(description="Скрыть с сайта", permissions=["change"])
    def hide(self, request, queryset):
        self.message_user(request, f"Скрыто: {queryset.update(is_hidden=True)}")
