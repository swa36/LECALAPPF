from celery import shared_task

from src.lekala_class.class_1C.ExChange1C import ExChange1C
from vehicles.images import sync_owner_images
from vehicles.models import Applicability, Generation


@shared_task(acks_late=True)
def update_applicability_images(applicability_uuid: str, descriptors: list[dict]):
    link = Applicability.objects.select_related("product").filter(uuid_1C=applicability_uuid).first()
    if link is None:
        return False
    return sync_owner_images(
        link, descriptors,
        lambda: ExChange1C().get_applicability_images(link.product.uuid_1C, link.uuid_1C),
    )


@shared_task(acks_late=True)
def update_generation_images(generation_uuid: str, descriptors: list[dict]):
    generation = Generation.objects.filter(uuid_1C=generation_uuid).first()
    if generation is None:
        return False
    return sync_owner_images(
        generation, descriptors, lambda: ExChange1C().get_generation_images(generation.uuid_1C),
    )
