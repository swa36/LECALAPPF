"""Видеоинструкции категорий: рядом с .mov кладётся .mp4, его и отдаёт сайт.

.mov играет не во всех браузерах (Chrome на Windows и Android), .mp4 с H.264/AAC — везде.
- H.264 + AAC (или без звука) — дорожки копируются без пересжатия (-c copy): быстро,
  качество и размер те же;
- всё остальное (HEVC с iPhone, ProRes, другой звук) — перекодируется в H.264/AAC,
  иначе и .mp4 не заиграет.
+faststart переносит индекс в начало — плеер стартует до полной загрузки.

.mp4 пишется во временный файл и подменяет готовый одной операцией: сайт никогда не
отдаст недописанное видео. Если .mov новее готового .mp4, .mp4 делается заново.
Запуск: автоматически после загрузки или выбора видео у категории в админке
(сигнал в catalog/models.py → задача catalog.tasks.prepare_category_videos),
вручную — manage.py prepare_category_videos.
Нужны ffmpeg и ffprobe в PATH (есть в образе бэкенда).
"""

import json
import os
import subprocess
from pathlib import Path

from django.conf import settings

# Перекодирование не должно занимать все ядра сервера: рядом работают сайт и обмен.
TRANSCODE_THREADS = "2"


def category_video_path(value: str) -> Path:
    """Путь к файлу из Category.file (хранится как 'media/video/<имя>')."""
    relative = value.replace("\\", "/").removeprefix("media/").lstrip("/")
    return Path(settings.MEDIA_ROOT) / relative


def probe_codecs(source: Path) -> tuple[str | None, str | None]:
    """(видеокодек, аудиокодек) первой дорожки каждого вида; None — дорожки нет."""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,codec_name",
         "-of", "json", str(source)],
        check=True, capture_output=True, text=True,
    )
    streams = json.loads(result.stdout or "{}").get("streams", [])

    def first(kind):
        return next((s.get("codec_name") for s in streams if s.get("codec_type") == kind), None)

    return first("video"), first("audio")


def _ffmpeg_args(source: Path, target: Path, transcode: bool) -> list[str]:
    args = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(source),
            "-map", "0:v:0", "-map", "0:a:0?"]
    if transcode:
        args += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                 "-c:a", "aac", "-b:a", "128k", "-threads", TRANSCODE_THREADS]
    else:
        args += ["-c", "copy"]
    return args + ["-movflags", "+faststart", str(target)]


def ensure_mp4(source: Path) -> str:
    """Готовит .mp4 рядом с source. Возвращает, что сделано:
    'mp4' — источник уже .mp4; 'missing' — файла нет; 'ready' — свежий .mp4 уже есть;
    'remux' — переупакован; 'transcode' — перекодирован."""
    if source.suffix.lower() == ".mp4":
        return "mp4"
    if not source.is_file():
        return "missing"
    target = source.with_suffix(".mp4")
    if target.is_file() and target.stat().st_mtime >= source.stat().st_mtime:
        return "ready"

    video, audio = probe_codecs(source)
    transcode = not (video == "h264" and audio in (None, "aac"))
    temporary = target.with_name(f"{target.stem}.tmp{target.suffix}")
    try:
        subprocess.run(_ffmpeg_args(source, temporary, transcode), check=True)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return "transcode" if transcode else "remux"


def prepare_category_videos(log=print) -> dict[str, int]:
    """Готовит .mp4 для видео всех категорий. Возвращает счётчики по исходам ensure_mp4."""
    from catalog.models import Category

    counts: dict[str, int] = {}
    files = Category.objects.exclude(file__isnull=True).exclude(file="").values_list("file", flat=True)
    for value in sorted(set(files)):
        source = category_video_path(value)
        status = ensure_mp4(source)
        counts[status] = counts.get(status, 0) + 1
        if status == "missing":
            log(f"Нет файла: {source}")
        elif status in ("remux", "transcode"):
            action = "переупакован" if status == "remux" else "перекодирован"
            log(f"{source.name} → {source.with_suffix('.mp4').name} ({action})")
    return counts
