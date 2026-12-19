"""Разово пережимает уже скачанные фото товаров (catalog/image_compress.py).

Берёт строки Images без source_hash: файл в них — ещё оригинал из 1С.
Запоминает отпечаток оригинала, файл заменяет пережатым под тем же именем,
адреса фото на сайте, в фидах и на WB не меняются. Повторный запуск
пропускает уже обработанные строки, прерванный можно запустить снова.
"""
import os

from django.core.management.base import BaseCommand

from catalog.image_compress import compress_jpeg, source_hash
from catalog.models import Images


class Command(BaseCommand):
    help = "Пережимает фото товаров, скачанные до сжатия (Images без source_hash)"

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true",
                            help="Только посчитать экономию, файлы и базу не трогать")
        parser.add_argument("--limit", type=int, default=0, help="Обработать не больше N фото")

    def handle(self, *args, dry_run=False, limit=0, **options):
        rows = Images.objects.filter(source_hash="").exclude(image="").order_by("pk")
        total = rows.count()
        if limit:
            rows = rows[:limit]
            total = min(total, limit)
        self.stdout.write(f"Фото к обработке: {total}" + (" (пробный прогон)" if dry_run else ""))

        done = skipped = failed = 0
        before = after = 0
        for img in rows.only("pk", "image").iterator(chunk_size=500):
            try:
                path = img.image.path
                with open(path, "rb") as file:
                    raw = file.read()
                data = compress_jpeg(raw)
            except Exception as exc:
                failed += 1
                self.stdout.write(f"  {img.image.name}: пропущено ({exc})")
                continue

            before += len(raw)
            after += len(data)
            if not dry_run:
                # Пока фото пережималось, get_img мог заменить фото товара целиком.
                if not Images.objects.filter(pk=img.pk, source_hash="").exists():
                    skipped += 1
                    continue
                if data is not raw:
                    tmp = f"{path}.tmp"
                    with open(tmp, "wb") as file:
                        file.write(data)
                    os.replace(tmp, path)
                Images.objects.filter(pk=img.pk).update(source_hash=source_hash(raw))
            done += 1
            if done % 500 == 0:
                self._progress(done, total, before, after)

        self._progress(done, total, before, after)
        self.stdout.write(self.style.SUCCESS(
            f"Готово: {done}, пропущено {skipped}, ошибок {failed}"
        ))

    def _progress(self, done, total, before, after):
        saved = (before - after) / 2**30
        self.stdout.write(
            f"  {done}/{total}: {before / 2**30:.2f} ГБ -> {after / 2**30:.2f} ГБ "
            f"(-{saved:.2f} ГБ)"
        )
