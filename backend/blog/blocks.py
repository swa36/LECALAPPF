"""Содержимое статьи: список блоков Editor.js.

Сервер не доверяет редактору: неизвестные типы и поля отбрасываются, HTML абзацев чистится, фото
принимаются только из этой же статьи. Пустые блоки выпадают — их некому показывать.
"""

import json
import re
from html import unescape
from urllib.parse import urlsplit

from django.conf import settings

from blog.sanitize import sanitize_inline_html, text_only
from storefront.video import PRODUCT_VIDEO_TITLE, video_source

MAX_BLOCKS = 300
MAX_PHOTOS = 100
MAX_BYTES = 500 * 1024

BLOCK_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
# NUL и половину эмодзи PostgreSQL не принимает: автосохранение повторяло бы такую запись без конца.
UNSTORABLE = re.compile("[\0\ud800-\udfff]")
IFRAME_SRC = re.compile(r"""<iframe\b[^>]*?\ssrc\s*=\s*["']([^"']+)""", re.IGNORECASE)


class BlocksError(ValueError):
    """Содержимое нельзя сохранить; текст показывается редактору."""


def site_host():
    return (urlsplit(settings.SITE_URL).hostname or "").removeprefix("www.")


def storable(value):
    return UNSTORABLE.sub("", str(value or ""))


def plain(value, limit):
    """Однострочный текст без разметки: на странице его экранирует Vue."""
    return " ".join(storable(value).split())[:limit].strip()


def rich(value):
    html = sanitize_inline_html(storable(value), site_host())
    # «<b> </b>» и «<br>» — пустой абзац, хотя строка и непустая.
    return html if text_only(html) else ""


def article_video(value):
    """Видео по ссылке или коду вставки; None — площадка не встраивается на сайт."""
    value = storable(value).strip()[:2000]
    frame = IFRAME_SRC.search(value)
    if frame:
        value = unescape(frame[1])
    if value.startswith("//"):
        value = f"https:{value}"
    elif value and "://" not in value:
        value = f"https://{value}"
    try:
        source = video_source(value, PRODUCT_VIDEO_TITLE)
    except ValueError:
        return None
    return source if source and source["kind"] == "embed" else None


def is_id(value):
    # bool — тоже int, и True стал бы записью №1.
    return type(value) is int and 0 < value < 2**63


def _paragraph(data, image_ids):
    text = rich(data.get("text"))
    return {"text": text} if text else None


def _header(data, image_ids):
    text = plain(data.get("text"), 200)
    return {"text": text, "level": 3 if data.get("level") == 3 else 2} if text else None


def _list(data, image_ids):
    items = data.get("items")
    items = [rich(item) for item in items if isinstance(item, str)] if isinstance(items, list) else []
    items = [item for item in items if item]
    if not items:
        return None
    style = "ordered" if data.get("style") == "ordered" else "unordered"
    # Нумерация, продолжающая список до фото: «4, 5, 6».
    start = data.get("start")
    numbered = style == "ordered" and type(start) is int and 1 < start < 1000
    return {"style": style, "items": items, **({"start": start} if numbered else {})}


def _photo(data, image_ids):
    image = data.get("image")
    if not is_id(image) or image not in image_ids:
        return None
    return {"image": image, "caption": plain(data.get("caption"), 300)}


def _video(data, image_ids):
    video = article_video(data.get("url"))
    return {"url": video["url"]} if video else None


def _product(data, image_ids):
    return {"id": data["id"]} if is_id(data.get("id")) else None


def _warning(data, image_ids):
    text = plain(data.get("text"), 1000)
    return {"text": text} if text else None


CLEANERS = {
    "header": _header,
    "list": _list,
    "paragraph": _paragraph,
    "photo": _photo,
    "product": _product,
    "video": _video,
    "warning": _warning,
}


def _clean_block(block, image_ids):
    if not isinstance(block, dict) or not isinstance(block.get("data"), dict):
        return None
    kind = block.get("type")
    cleaner = CLEANERS.get(kind) if isinstance(kind, str) else None
    return cleaner(block["data"], image_ids) if cleaner else None


def clean_blocks(raw, image_ids):
    """Список блоков, который можно хранить и показывать."""
    if not isinstance(raw, list):
        raise BlocksError("Содержимое статьи повреждено.")
    if len(raw) > MAX_BLOCKS:
        raise BlocksError(f"В статье больше {MAX_BLOCKS} блоков. Разделите её на две.")
    if len(json.dumps(raw, ensure_ascii=False).encode(errors="replace")) > MAX_BYTES:
        raise BlocksError("Статья слишком большая. Разделите её на две.")

    result, used = [], set()
    for block in raw:
        data = _clean_block(block, image_ids)
        if data is None:
            continue
        block_id = block.get("id")
        if not isinstance(block_id, str) or not BLOCK_ID.fullmatch(block_id) or block_id in used:
            # Повтор того же PATCH без id должен дать ту же рабочую копию.
            block_id = f"block-{len(result)}"
            while block_id in used:
                block_id += "-"
        used.add(block_id)
        result.append({"id": block_id, "type": block["type"], "data": data})
    if sum(block["type"] == "photo" for block in result) > MAX_PHOTOS:
        raise BlocksError(f"В статье больше {MAX_PHOTOS} фото. Разделите её на две.")
    return result


def image_ids(blocks):
    return {block["data"]["image"] for block in blocks or [] if block["type"] == "photo"}


def product_ids(blocks):
    """Товары из текста без повторов, в порядке появления."""
    return list(dict.fromkeys(block["data"]["id"] for block in blocks or [] if block["type"] == "product"))
