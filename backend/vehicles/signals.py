from django.db import transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from vehicles.models import ApplicabilityImage, GenerationImage


@receiver(post_delete, sender=ApplicabilityImage)
@receiver(post_delete, sender=GenerationImage)
def delete_image_file(sender, instance, **kwargs):
    """Файл удаляется после коммита: при откате транзакции он ещё нужен."""
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: storage.delete(name))
