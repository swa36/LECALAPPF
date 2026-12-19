"""Фото товаров хранятся пережатыми: JPEG, качество 85, не больше 2000 px по длинной стороне.

1С отдаёт тяжёлые оригиналы (часто JPEG качества 100). На сайте, в фидах и на
WB разницы с пережатыми не видно, а места на диске они занимают в 2–8 раз больше.
Чтобы понять, сменились ли фото в 1С, в Images.source_hash хранится отпечаток
оригинала (ExChange1C.get_img).
"""
import hashlib
import io

from PIL import Image, ImageOps

MAX_SIDE = 2000
QUALITY = 85


def source_hash(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def compress_jpeg(raw: bytes) -> bytes:
    """Пережатый JPEG; лёгкий JPEG без уменьшения возвращается как есть."""
    image = Image.open(io.BytesIO(raw))
    source_format = image.format
    icc_profile = image.info.get("icc_profile")
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "P"):
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    elif image.mode != "RGB":
        image = image.convert("RGB")

    resized = max(image.size) > MAX_SIDE
    if resized:
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)

    out = io.BytesIO()
    options = {"quality": QUALITY, "optimize": True, "progressive": True}
    if icc_profile:
        options["icc_profile"] = icc_profile
    image.save(out, "JPEG", **options)
    data = out.getvalue()
    if source_format == "JPEG" and not resized and len(data) >= len(raw):
        return raw
    return data
