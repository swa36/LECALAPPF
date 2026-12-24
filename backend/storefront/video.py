"""Видео на странице товара: ссылка товара из 1С и инструкция по оклейке из категории.

Rutube, VK Видео и YouTube встраиваются плеером. Дзен ссылку на встраивание из ссылки
просмотра не даёт, поэтому он, как и любой другой сайт, показывается карточкой-ссылкой.
Инструкции категорий — свои файлы в media/video; рядом с .mov кладётся .mp4
(manage.py prepare_category_videos), его и отдаём.
"""

import re
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from django.conf import settings

PRODUCT_VIDEO_TITLE = "Видео"
INSTRUCTION_TITLE = "Инструкция по оклейке"

_RUTUBE = re.compile(r"^/(?:video/(?:private/)?|shorts/|play/embed/)([0-9a-f]{32})/?$")
_VK = re.compile(r"video(-?\d+)_(\d+)")
_YOUTUBE_ID = re.compile(r"^[\w-]{11}$")
_HOST_NAMES = {
    "dzen.ru": "Дзен",
    "zen.yandex.ru": "Дзен",
    "disk.yandex.ru": "Яндекс Диск",
    "yadi.sk": "Яндекс Диск",
}


def _host(netloc: str) -> str:
    host = netloc.lower().split(":")[0]
    return host.removeprefix("www.").removeprefix("m.")


def _rutube(parts) -> str | None:
    match = _RUTUBE.match(parts.path)
    if not match:
        return None
    key = parse_qs(parts.query).get("p")
    query = f"?{urlencode({'p': key[0]})}" if key else ""
    return f"https://rutube.ru/play/embed/{match.group(1)}/{query}"


def _vk(parts) -> str | None:
    query = parse_qs(parts.query)
    if parts.path == "/video_ext.php":
        # Адрес из кода вставки. Без hash ролик «по ссылке» не откроется.
        owner, video, key = (query.get(name, [""])[0] for name in ("oid", "id", "hash"))
        if not re.fullmatch(r"-?\d+", owner) or not re.fullmatch(r"\d+", video):
            return None
        tail = f"&{urlencode({'hash': key})}" if key else ""
        return f"https://vkvideo.ru/video_ext.php?oid={owner}&id={video}&hd=2{tail}"
    match = _VK.search(parts.path) or _VK.search(" ".join(query.get("z", [])))
    if not match:
        return None
    return f"https://vkvideo.ru/video_ext.php?oid={match.group(1)}&id={match.group(2)}&hd=2"


def _youtube(parts, host) -> str | None:
    if host == "youtu.be":
        candidate = parts.path.strip("/")
    elif parts.path == "/watch":
        candidate = parse_qs(parts.query).get("v", [""])[0]
    else:
        segments = parts.path.strip("/").split("/")
        candidate = segments[1] if len(segments) == 2 and segments[0] in ("shorts", "embed", "live") else ""
    return f"https://www.youtube-nocookie.com/embed/{candidate}" if _YOUTUBE_ID.match(candidate) else None


def video_source(value: str | None, title: str) -> dict | None:
    url = (value or "").strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    host = _host(parts.netloc)
    if host == "rutube.ru":
        provider, src = "Rutube", _rutube(parts)
    elif host in ("vk.com", "vkvideo.ru", "vk.ru"):
        provider, src = "VK Видео", _vk(parts)
    elif host in ("youtube.com", "youtube-nocookie.com", "youtu.be"):
        provider, src = "YouTube", _youtube(parts, host)
    else:
        provider, src = _HOST_NAMES.get(host, host), None
    return {"kind": "embed" if src else "link", "title": title, "provider": provider, "url": url, "src": src}


def _media_file_url(value: str) -> str | None:
    relative = value.replace("\\", "/").removeprefix("media/").lstrip("/")
    if not relative:
        return None
    root = Path(settings.MEDIA_ROOT)
    for candidate in (str(Path(relative).with_suffix(".mp4")).replace("\\", "/"), relative):
        if (root / candidate).is_file():
            return f"{settings.MEDIA_URL}{candidate}"
    return None


def category_instruction(categories) -> dict | None:
    """categories — путь от корня до категории товара. Берём ближайшую к товару
    категорию с инструкцией: сначала свой файл, иначе ссылку."""
    for item in reversed(categories):
        file_url = _media_file_url(item.file) if item.file else None
        if file_url:
            return {"kind": "file", "title": INSTRUCTION_TITLE, "provider": "", "url": file_url, "src": file_url}
        source = video_source(item.video_instruction_url, INSTRUCTION_TITLE)
        if source:
            return source
    return None


def product_videos(urls, categories) -> list[dict]:
    """Видео товара (первая рабочая ссылка из реквизита URL), затем инструкция раздела; без повтора."""
    product_video = next(filter(None, (video_source(url, PRODUCT_VIDEO_TITLE) for url in urls)), None)
    instruction = category_instruction(categories)
    videos = [video for video in (product_video, instruction) if video]
    if len(videos) == 2 and videos[0]["url"] == videos[1]["url"]:
        videos.pop()
    return videos
