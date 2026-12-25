from datetime import timedelta

from celery import shared_task
from django.db import transaction
from django.utils import timezone

from blog.blocks import image_ids
from blog.models import Article, ArticleImage

# Неделя запаса после загрузки фото и после последней правки статьи: удалённый блок с фото редактор может вернуть
# через «Отменить».
KEEP_UNUSED = timedelta(days=7)


def used_image_ids(article):
    draft = article.draft or {}
    return (
        image_ids(article.blocks)
        | image_ids(draft.get("blocks"))
        | {article.cover_id, draft.get("cover")}
    )


@shared_task(name="blog.cleanup_article_images")
def cleanup_article_images():
    """Удаляет фото, которых нет ни в живой версии статьи, ни в правках."""
    old = ArticleImage.objects.filter(created_at__lt=timezone.now() - KEEP_UNUSED)
    removed = 0
    for pk in old.order_by().values_list("article_id", flat=True).distinct().iterator():
        with transaction.atomic():
            article = Article.objects.select_for_update().filter(pk=pk).first()
            if article and article.updated_at <= timezone.now() - KEEP_UNUSED:
                unused = old.filter(article=article).exclude(
                    pk__in=used_image_ids(article) - {None}
                )
                removed += unused.delete()[0]
    return removed
