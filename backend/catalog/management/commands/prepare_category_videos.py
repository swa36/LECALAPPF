"""Кладёт рядом с видеоинструкцией категории (.mov) её копию в .mp4 для сайта.

Видео уже в H.264/AAC, поэтому дорожки копируются без пересжатия (-c copy): быстро,
размер тот же. +faststart переносит индекс в начало — плеер стартует до полной загрузки.
Нужен ffmpeg в PATH. Готовые .mp4 не трогаются; запускать повторно безопасно.
"""

import subprocess
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from catalog.models import Category


class Command(BaseCommand):
    help = "Переупаковать видеоинструкции категорий из .mov в .mp4 для сайта"

    def handle(self, *args, **options):
        root = Path(settings.MEDIA_ROOT)
        done = 0
        files = Category.objects.exclude(file__isnull=True).exclude(file="").values_list("file", flat=True)
        for value in sorted(set(files)):
            source = root / value.replace("\\", "/").removeprefix("media/").lstrip("/")
            target = source.with_suffix(".mp4")
            if source.suffix.lower() == ".mp4" or target.is_file():
                continue
            if not source.is_file():
                self.stdout.write(self.style.WARNING(f"Нет файла: {source}"))
                continue
            subprocess.run(
                ["ffmpeg", "-hide_banner", "-loglevel", "error", "-n", "-i", str(source),
                 "-map", "0:v:0", "-map", "0:a:0?", "-c", "copy", "-movflags", "+faststart", str(target)],
                check=True,
            )
            done += 1
            self.stdout.write(f"{source.name} → {target.name}")
        self.stdout.write(self.style.SUCCESS(f"Готово: {done}"))
