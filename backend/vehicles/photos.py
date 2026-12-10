"""Фото машины у марки и модели: webp не больше 800 px, новое имя при каждой загрузке.

На сайте это только миниатюры (плитка ~230×130), а места на проде мало.
"""

from uuid import uuid4

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import UnidentifiedImageError

from vehicles.images import to_webp

PHOTO_MAX_SIDE = 800


def make_photo_path(instance, filename):
    return f"vehicles/makes/photos/{instance.slug}-{uuid4().hex[:8]}.webp"


def model_photo_path(instance, filename):
    return f"vehicles/models/photos/{instance.make.slug}-{instance.slug}-{uuid4().hex[:8]}.webp"


def prepare_photo(instance) -> None:
    """Новый, ещё не сохранённый файл в instance.photo → webp 800 px. Битую картинку не пропускает."""
    photo = instance.photo
    if not photo or photo._committed:
        return
    photo.open("rb")
    photo.seek(0)
    try:
        data = to_webp(photo.read(), max_side=PHOTO_MAX_SIDE)
    except (UnidentifiedImageError, OSError, ValueError) as error:
        raise ValidationError({"photo": "Не удалось прочитать картинку. Загрузите JPG, PNG или WEBP."}) from error
    # Имя задаёт upload_to; ContentFile нужен, чтобы поле считало файл новым.
    instance.photo = ContentFile(data, name="photo.webp")
