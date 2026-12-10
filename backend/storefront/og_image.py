import logging
import os
from uuid import uuid4
from hashlib import sha1
from io import BytesIO

from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

WIDTH, HEIGHT = 1200, 630
MAX_BYTES = 300 * 1024
QUALITIES = (85, 75, 65, 55)


def render_og_jpeg(image):
    image = ImageOps.exif_transpose(image)
    rgba = image.convert("RGBA")
    flat = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
    flat.alpha_composite(rgba)
    photo = ImageOps.contain(flat.convert("RGB"), (WIDTH, HEIGHT), Image.LANCZOS)
    canvas = Image.new("RGB", (WIDTH, HEIGHT), (255, 255, 255))
    canvas.paste(photo, ((WIDTH - photo.width) // 2, (HEIGHT - photo.height) // 2))
    for quality in QUALITIES:
        with BytesIO() as buffer:
            canvas.save(buffer, format="JPEG", quality=quality, optimize=True, progressive=True)
            data = buffer.getvalue()
        if len(data) <= MAX_BYTES:
            break
    return data


def _write_atomically(storage, target, data):
    """Пишем во временный файл и переименовываем: недописанный JPEG никто не увидит."""
    temporary = storage.path(f"og/.tmp-{uuid4().hex}.jpg")
    os.makedirs(os.path.dirname(temporary), exist_ok=True)
    try:
        with open(temporary, "wb") as handle:
            handle.write(data)
        os.replace(temporary, storage.path(target))
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def og_image_url(field_file):
    if not field_file:
        return None
    storage = field_file.storage
    name = field_file.name
    try:
        modified = storage.get_modified_time(name).timestamp()
        key = sha1(f"{name}:{modified}".encode()).hexdigest()[:16]
        target = f"og/{key}.jpg"
        if not storage.exists(target):
            with storage.open(name) as source, Image.open(source) as image:
                data = render_og_jpeg(image)
            if len(data) > MAX_BYTES:
                logger.warning(
                    "Превью из %s больше %d КБ даже при качестве %d", name, MAX_BYTES // 1024, QUALITIES[-1],
                )
            _write_atomically(storage, target, data)
        return storage.url(target)
    except Exception:
        logger.warning("Не удалось сделать превью для ссылок из %s", name, exc_info=True)
        return None
