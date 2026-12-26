from django.contrib import admin

from reviews.models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    """Отзывы приходят с площадок, здесь меняют только показ на сайте."""

    list_display = ("posted_at", "source", "rating", "excerpt", "product", "status")
    list_display_links = ("posted_at", "excerpt")
    list_filter = ("status", "source", "rating")
    search_fields = ("text", "pros", "cons", "product__name", "product__article_1C")
    list_select_related = ("product",)
    actions = ("publish", "hide")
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
