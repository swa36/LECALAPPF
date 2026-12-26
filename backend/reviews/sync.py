import logging

from django.db import transaction

from reviews.models import Review
from reviews.moderation import needs_check
from reviews.sources import SourceReview

logger = logging.getLogger(__name__)

CONTENT_FIELDS = ("rating", "text", "pros", "cons")
SYNC_FIELDS = (*CONTENT_FIELDS, "product_id", "product_title", "posted_at")


def _initial_status(review: SourceReview) -> str:
    return Review.CHECK if needs_check(review.text, review.pros, review.cons) else Review.PUBLISHED


@transaction.atomic
def save_reviews(source: str, incoming: list[SourceReview]) -> dict[str, int]:
    """Приводит отзывы площадки к полученному списку. Решение «Скрыт» из админки не меняет никогда."""
    incoming = [review for review in incoming if review.text or review.pros or review.cons]
    stored = {review.external_id: review for review in Review.objects.select_for_update().filter(source=source)}
    stored_before = len(stored)
    result = {"created": 0, "updated": 0, "deleted": 0}

    for item in {review.external_id: review for review in incoming}.values():
        review = stored.pop(item.external_id, None)
        if review is None:
            Review.objects.create(
                source=source, external_id=item.external_id, status=_initial_status(item),
                **{field: getattr(item, field) for field in SYNC_FIELDS},
            )
            result["created"] += 1
            continue
        changed = [field for field in SYNC_FIELDS if getattr(review, field) != getattr(item, field)]
        if not changed:
            continue
        for field in changed:
            setattr(review, field, getattr(item, field))
        # Одобрение относилось к прежнему тексту.
        if review.status != Review.HIDDEN and set(changed) & {"text", "pros", "cons"}:
            review.status = _initial_status(item)
        review.save()
        result["updated"] += 1

    # В stored остались отзывы, которых на площадке больше нет.
    if len(stored) * 2 > stored_before:
        logger.error("Reviews %s: %s of %s disappeared, keeping them", source, len(stored), stored_before)
    elif stored:
        result["deleted"] = len(stored)
        Review.objects.filter(pk__in=[review.pk for review in stored.values()]).delete()
    return result
