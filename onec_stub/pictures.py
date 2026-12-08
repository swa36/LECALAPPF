"""Картинки заглушки 1С: фото поколения (силуэт с подписью) и фото связки (фото товара с плашкой)."""
import io

from PIL import Image, ImageDraw, ImageFont

BRAND = (54, 94, 220)


def _font(size: int):
    for name in ("arial.ttf", "DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _jpeg(image: Image.Image) -> bytes:
    out = io.BytesIO()
    image.convert("RGB").save(out, format="JPEG", quality=85)
    return out.getvalue()


def generation_picture(title: str) -> bytes:
    image = Image.new("RGB", (800, 450), BRAND)
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((140, 200, 660, 300), radius=30, fill=(235, 240, 255))
    draw.polygon([(250, 200), (330, 130), (500, 130), (570, 200)], fill=(235, 240, 255))
    for x in (250, 550):
        draw.ellipse((x - 45, 255, x + 45, 345), fill=(29, 36, 51))
    draw.text((40, 380), title, font=_font(32), fill="white")
    return _jpeg(image)


def link_picture(base: bytes | None, caption: str) -> bytes:
    try:
        image = Image.open(io.BytesIO(base)).convert("RGB") if base else None
    except Exception:
        image = None
    if image is None or min(image.size) < 50:
        image = Image.new("RGB", (800, 600), (220, 224, 232))
    image.thumbnail((1200, 1200))
    draw = ImageDraw.Draw(image)
    height = max(image.height // 8, 40)
    draw.rectangle((0, image.height - height, image.width, image.height), fill=BRAND)
    draw.text((20, image.height - height + height // 4), caption, font=_font(height // 2), fill="white")
    return _jpeg(image)
