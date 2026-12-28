"""Импорт подготовленных статей с картинками в раздел /blog/.

По умолчанию работает в режиме отчёта (ничего не меняет в базе). С флагом --apply создаёт
черновики, а с --apply --publish — сразу публикует статьи.
"""

import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from blog import publishing
from blog.images import ImageError, store_image
from blog.models import Article
from catalog.models import Category, Product
from vehicles.models import Make


def discover_manifests(source: Path) -> list[Path]:
    """Находит файлы article.json: один файл, папку статьи или папку с набором статей."""
    if not source.exists():
        raise CommandError(f"Путь не найден: {source}")
    if source.is_file():
        return [source]
    direct = source / "article.json"
    if direct.is_file():
        return [direct]
    manifests = sorted(path for path in source.glob("*/article.json") if path.is_file())
    if not manifests:
        raise CommandError(f"В папке {source} не найдено ни одного файла article.json.")
    return manifests


def resolve_image(article_dir: Path, filename: str) -> Path:
    path = (article_dir / filename).resolve()
    try:
        path.relative_to(article_dir.resolve())
    except ValueError as error:
        raise CommandError(f"Картинка {filename!r} выходит за пределы папки {article_dir}.") from error
    if not path.is_file():
        raise CommandError(f"Файл картинки не найден: {path}")
    return path


def load_manifest(manifest_path: Path) -> tuple[dict, list[Path]]:
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise CommandError(f"Не удалось прочитать {manifest_path}: {error}") from error
    if not isinstance(data, dict):
        raise CommandError(f"{manifest_path}: ожидается JSON-объект.")

    article_dir = manifest_path.parent
    files: list[Path] = []
    cover = data.get("cover")
    if cover:
        files.append(resolve_image(article_dir, cover))
    for block in data.get("blocks") or []:
        if isinstance(block, dict) and block.get("type") == "photo":
            filename = (block.get("data") or {}).get("file")
            if filename:
                files.append(resolve_image(article_dir, filename))
    return data, files


def existing_titles() -> set[str]:
    return {
        title.casefold()
        for article in Article.objects.only("title", "draft")
        if (title := article.working_title.strip())
    }


def resolve_links(data: dict) -> tuple[dict, list[str]]:
    warnings: list[str] = []

    category_slugs = data.get("category_slugs") or []
    categories_by_slug = {
        slug: pk for slug, pk in Category.objects.filter(slug__in=category_slugs).values_list("slug", "pk")
    }
    missing_categories = [slug for slug in category_slugs if slug not in categories_by_slug]
    if missing_categories:
        warnings.append(f"не найдены разделы каталога: {', '.join(missing_categories)}")

    make_slugs = data.get("make_slugs") or []
    makes_by_slug = {
        slug: pk for slug, pk in Make.objects.filter(slug__in=make_slugs).values_list("slug", "pk")
    }
    missing_makes = [slug for slug in make_slugs if slug not in makes_by_slug]
    if missing_makes:
        warnings.append(f"не найдены марки: {', '.join(missing_makes)}")

    product_articles = data.get("product_articles") or []
    products_by_article = {
        art: pk for art, pk in Product.objects.filter(article_1C__in=product_articles).values_list("article_1C", "pk")
    }
    missing_products = [art for art in product_articles if art not in products_by_article]
    if missing_products:
        warnings.append(f"не найдены товары по артикулу 1С: {', '.join(missing_products)}")

    links = {
        "for_all": bool(data.get("for_all", False)),
        "categories": [categories_by_slug[slug] for slug in category_slugs if slug in categories_by_slug],
        "makes": [makes_by_slug[slug] for slug in make_slugs if slug in makes_by_slug],
        "products": [products_by_article[art] for art in product_articles if art in products_by_article],
    }
    return links, warnings


def upload_photo(article: Article, path: Path):
    uploaded = SimpleUploadedFile(path.name, path.read_bytes())
    try:
        return store_image(article, uploaded)
    except ImageError as error:
        raise CommandError(f"Ошибка загрузки фото {path.name}: {error}") from error


class Command(BaseCommand):
    help = "Импортирует подготовленные статьи (article.json + картинки) в раздел /blog/."

    def add_arguments(self, parser):
        parser.add_argument(
            "source",
            help="Путь к папке со статьями, отдельной папке статьи или файлу article.json.",
        )
        parser.add_argument(
            "--apply",
            action="store_true",
            help="Записать статьи в базу (без флага — только проверка и отчёт).",
        )
        parser.add_argument(
            "--publish",
            action="store_true",
            help="Сразу опубликовать импортированные статьи (используется вместе с --apply).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help="Создать статью, даже если в базе уже есть статья с таким же заголовком.",
        )
        parser.add_argument(
            "--author",
            default="",
            help="Username или email автора (по умолчанию — первый суперпользователь).",
        )

    def _resolve_author(self, identifier: str):
        User = get_user_model()
        if identifier:
            user = (
                User.objects.filter(username=identifier).first()
                or User.objects.filter(email__iexact=identifier).first()
            )
            if not user:
                raise CommandError(f"Пользователь {identifier!r} не найден.")
            return user
        return User.objects.filter(is_superuser=True).order_by("pk").first()

    def handle(self, *args, **options):
        apply_changes = options["apply"]
        publish_now = options["publish"]
        force = options["force"]
        if publish_now and not apply_changes:
            raise CommandError("Флаг --publish требует --apply.")

        manifests = discover_manifests(Path(options["source"]))
        author = self._resolve_author(options["author"])
        known_titles = existing_titles()

        prepared = []
        for manifest_path in manifests:
            data, files = load_manifest(manifest_path)
            links, warnings = resolve_links(data)
            prepared.append((manifest_path, data, files, links, warnings))

        if not apply_changes:
            self.stdout.write(f"Режим проверки (без записи). Найдено статей: {len(prepared)}.")
            for manifest_path, data, files, links, warnings in prepared:
                title = str(data.get("title") or "").strip()
                duplicate = title.casefold() in known_titles
                status_note = "ПРОПУСК (уже есть)" if duplicate and not force else "к импорту"
                self.stdout.write(
                    f"- [{status_note}] {title} | фото: {len(files)} | "
                    f"разделов: {len(links['categories'])} | для всех: {links['for_all']}"
                )
                for warning in warnings:
                    self.stdout.write(self.style.WARNING(f"  ! {warning}"))
            self.stdout.write("Для записи в базу добавьте --apply (и --publish для немедленной публикации).")
            return

        created_count = 0
        skipped_count = 0
        for manifest_path, data, _, links, warnings in prepared:
            title = str(data.get("title") or "").strip()
            if title.casefold() in known_titles and not force:
                skipped_count += 1
                self.stdout.write(self.style.WARNING(f"Пропуск (уже есть в базе): {title}"))
                continue

            for warning in warnings:
                self.stdout.write(self.style.WARNING(f"[{title}] {warning}"))

            article = self._import_one(manifest_path.parent, data, links, author, publish_now)
            known_titles.add(title.casefold())
            created_count += 1
            mode = f"опубликована (/blog/{article.slug}/)" if publish_now else f"черновик (/blog/editor/{article.pk}/)"
            self.stdout.write(self.style.SUCCESS(f"Импортирована #{article.pk}: {title} — {mode}"))

        self.stdout.write(f"Готово: создано {created_count}, пропущено {skipped_count}.")

    def _import_one(self, article_dir: Path, data: dict, links: dict, author, publish_now: bool) -> Article:
        stored_files: list = []
        try:
            with transaction.atomic():
                article = Article.objects.create(created_by=author, updated_by=author)
                uploaded_cache: dict[str, int] = {}

                def get_image_id(filename: str) -> int:
                    if filename not in uploaded_cache:
                        record = upload_photo(article, resolve_image(article_dir, filename))
                        stored_files.append(record.image)
                        uploaded_cache[filename] = record.pk
                    return uploaded_cache[filename]

                cover_id = get_image_id(data["cover"]) if data.get("cover") else None

                blocks = []
                for raw_block in data.get("blocks") or []:
                    block = dict(raw_block)
                    block_data = dict(block.get("data") or {})
                    if block.get("type") == "photo" and block_data.get("file"):
                        block_data["image"] = get_image_id(block_data.pop("file"))
                    block["data"] = block_data
                    blocks.append(block)

                payload = {
                    "title": data.get("title", ""),
                    "description": data.get("description", ""),
                    "cover": cover_id,
                    "blocks": blocks,
                    "for_all": links["for_all"],
                    "categories": links["categories"],
                    "makes": links["makes"],
                    "products": links["products"],
                }
                article = publishing.save_draft(article.pk, payload, article.revision, author)
                if publish_now:
                    article = publishing.publish(article.pk, article.revision, author)
                return article
        except Exception:
            for field_file in stored_files:
                if field_file.name:
                    field_file.storage.delete(field_file.name)
            raise
