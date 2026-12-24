from django.contrib import admin

from blog.models import Article
from blog.publishing import unpublish


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    """Список, снятие с публикации и удаление. Пишут статьи на сайте: /blog/editor/."""

    list_display = ("__str__", "status", "published_at", "created_by", "updated_at")
    list_filter = ("status", "for_all")
    search_fields = ("title", "slug")
    list_select_related = ("created_by",)
    actions = ("unpublish_selected",)
    fields = (
        "title", "slug", "status", "description", "for_all", "makes", "car_models", "generations", "categories",
        "blocks", "cover", "published_at", "modified_at", "created_by", "updated_by", "created_at", "updated_at",
    )
    readonly_fields = fields

    def has_add_permission(self, request):
        return False

    @admin.action(description="Снять с публикации", permissions=["change"])
    def unpublish_selected(self, request, queryset):
        count = 0
        for article in queryset.filter(status=Article.PUBLISHED):
            unpublish(article.pk, article.revision, request.user)
            count += 1
        self.message_user(request, f"Снято с публикации: {count}")
