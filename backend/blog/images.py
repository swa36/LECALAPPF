"""Фото статей: проверка, поворот, сжатие. Уменьшенные копии для страниц делает imgproxy.

Оригинал не хранится: в EXIF снимка с телефона лежат координаты съёмки.
"""

import io
import warnings

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from blog.models import ArticleImage

MAX_FILE_SIZE = 20 * 1024 * 1024
MAX_PIXELS = 50_000_000
MAX_IMAGES = 200
IMAGE_SIZE = 1920
QUALITY = 85
# MPO — JPEG с дополнительным кадром, так снимают многие телефоны.
FORMATS = {"JPEG", "MPO", "PNG", "WEBP"}


class ImageError(ValueError):
    """Фото не принято; текст показывается редактору."""


def store_image(article, file):
    if not file:
        raise ImageError("Файл не выбран.")
    if file.size > MAX_FILE_SIZE:
        raise ImageError("Фото больше 20 МБ. Уменьшите его и загрузите снова.")
    if article.images.count() >= MAX_IMAGES:
        raise ImageError(f"В статью уже загружено {MAX_IMAGES} фото.")

    image, icc = open_photo(file)
    image.thumbnail((IMAGE_SIZE, IMAGE_SIZE), Image.LANCZOS)
    record = ArticleImage(article=article, width=image.width, height=image.height)
    record.image.save("image.jpg", jpeg_file(image, icc), save=False)
    try:
        record.save()
    except Exception:
        record.image.storage.delete(record.image.name)
        raise
    return record


def open_photo(file):
    """RGB-картинка в правильной ориентации и её цветовой профиль."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", Image.DecompressionBombWarning)
            file.seek(0)
            with Image.open(file) as source:
                if source.format not in FORMATS:
                    raise ImageError("Подходят фото JPG, PNG и WebP.")
                if source.width * source.height > MAX_PIXELS:
                    raise ImageError(
                        "Фото больше 50 мегапикселей. Уменьшите его и загрузите снова."
                    )
                # JPEG сразу декодируется уменьшенным: 50 Мп в памяти — 150 МБ.
                source.draft("RGB", (IMAGE_SIZE, IMAGE_SIZE))
                icc = source.info.get("icc_profile") if source.mode == "RGB" else None
                image = ImageOps.exif_transpose(source)
                if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
                    # JPEG без прозрачности: прозрачный фон стал бы чёрным.
                    image = image.convert("RGBA")
                    background = Image.new("RGB", image.size, "white")
                    background.paste(image, mask=image.getchannel("A"))
                    return background, icc
                return image.convert("RGB"), icc
    except ImageError:
        raise
    # SyntaxError бросает разбор битого PNG.
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
        raise ImageError("Файл не похож на фото или повреждён.") from error


def jpeg_file(image, icc):
    # Без явного exif Pillow взял бы его из info вместе с координатами съёмки.
    buffer = io.BytesIO()
    image.save(
        buffer,
        "JPEG",
        quality=QUALITY,
        optimize=True,
        progressive=True,
        exif=b"",
        **({"icc_profile": icc} if icc else {}),
    )
    return ContentFile(buffer.getvalue())
