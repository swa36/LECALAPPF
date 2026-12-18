"""Кладёт рядом с видеоинструкцией категории (.mov) её копию в .mp4 для сайта.

Логика — catalog/videos.py: H.264/AAC переупаковывается без пересжатия, остальное
перекодируется в H.264/AAC. Свежие .mp4 не трогаются; запускать повторно безопасно.
После загрузки видео в админке то же делает задача catalog.tasks.prepare_category_videos.
"""

from django.core.management.base import BaseCommand

from catalog.videos import prepare_category_videos


class Command(BaseCommand):
    help = "Подготовить .mp4 для видеоинструкций категорий (из .mov и других форматов)"

    def handle(self, *args, **options):
        counts = prepare_category_videos(log=lambda line: self.stdout.write(
            self.style.WARNING(line) if line.startswith("Нет файла") else line
        ))
        done = counts.get("remux", 0) + counts.get("transcode", 0)
        self.stdout.write(self.style.SUCCESS(f"Готово: {done}"))
