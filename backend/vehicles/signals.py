from django.db import transaction
from django.db.models.signals import post_delete, pre_save
from django.dispatch import receiver

from vehicles.models import ApplicabilityImage, CarModel, GenerationImage, Make


@receiver(post_delete, sender=ApplicabilityImage)
@receiver(post_delete, sender=GenerationImage)
def delete_image_file(sender, instance, **kwargs):
    """Файл удаляется после коммита: при откате транзакции он ещё нужен."""
    if instance.image:
        storage, name = instance.image.storage, instance.image.name
        transaction.on_commit(lambda: storage.delete(name))


def _delete_after_commit(storage, name):
    transaction.on_commit(lambda: storage.delete(name))


@receiver(pre_save, sender=Make)
@receiver(pre_save, sender=CarModel)
def delete_replaced_photo(sender, instance, **kwargs):
    """Старое фото удаляется, когда его заменили или очистили."""
    update_fields = kwargs.get("update_fields")
    if not instance.pk or (update_fields is not None and "photo" not in update_fields):
        return
    old = sender.objects.filter(pk=instance.pk).values_list("photo", flat=True).first()
    if old and old != instance.photo.name:
        _delete_after_commit(sender._meta.get_field("photo").storage, old)


@receiver(post_delete, sender=Make)
@receiver(post_delete, sender=CarModel)
def delete_photo_file(sender, instance, **kwargs):
    if instance.photo:
        _delete_after_commit(instance.photo.storage, instance.photo.name)
