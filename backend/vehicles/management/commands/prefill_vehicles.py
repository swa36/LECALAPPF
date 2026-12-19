import os
import tempfile
from collections import Counter
from datetime import datetime

import requests
from django.conf import settings
from django.core.management.base import BaseCommand
from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from catalog.models import Product
from vehicles.avito_catalog import CATALOG_URL, Matcher, load_catalog
from vehicles.models import Applicability
from vehicles.prefill import apply_links, make_folder, zone_by_name, zone_for


class Command(BaseCommand):
    help = ("Машины и зоны товаров, которых ещё нет в 1С: машины — по наименованию и каталогу Авито, "
            "зоны — по папкам каталога. Без --execute только отчёт. 1С потом заменит их своими.")

    def add_arguments(self, parser):
        parser.add_argument("--execute", action="store_true", help="Записать в базу (без флага — только отчёт).")
        parser.add_argument("--catalog", default=CATALOG_URL, help="Autocatalog.xml: путь или адрес.")
        parser.add_argument("--report", help="Куда сохранить отчёт .xlsx (по умолчанию logs/).")
        parser.add_argument("--skip-zones", action="store_true", help="Не трогать зоны.")

    def handle(self, *args, **options):
        execute = options["execute"]
        makes = self._load(options["catalog"])
        matcher = Matcher(makes)
        products = list(Product.objects.filter(is_archive=False)
                        .select_related("category__parent__parent__parent")
                        .prefetch_related("applicability__generation", "zones").order_by("article_1C"))
        for product in products:
            # товары с той же машиной, что у товара из 1С, получают те же поколения, что выбрала 1С
            from_1c = [link.generation.avito_id for link in product.applicability.all()
                       if link.source == Applicability.SOURCE_1C and link.generation.avito_id]
            if from_1c:
                matcher.learn(product.name, make_folder(product), from_1c)

        found, missing, totals = [], [], Counter()
        for product in products:
            if any(link.source == Applicability.SOURCE_1C for link in product.applicability.all()):
                totals["из 1С"] += 1
                continue
            folder = make_folder(product)
            matches, reason = matcher.match(product.name, folder)
            if not matches:
                missing.append((product, folder, reason))
                continue
            totals["подобрано"] += 1
            found.extend((product, match) for match in matches)
            if execute:
                result = apply_links(product, matches)
                totals["связок создано"] += result.created
                totals["связок удалено"] += result.deleted

        zones = Counter()
        if not options["skip_zones"]:
            for product in products:
                zone = zone_for(product)
                if zone is None or product.zones.all():
                    continue
                zones[zone] += 1
                if execute:
                    product.zones.add(zone_by_name(*zone))

        path = self._report(options["report"], found, missing, zones, totals, len(products))
        self.stdout.write(
            f"{'ЗАПИСАНО' if execute else 'ПРОБНЫЙ ПРОГОН, база не менялась'}: товаров {len(products)}, "
            f"с машинами из 1С {totals['из 1С']}, подобрано {totals['подобрано']} "
            f"({len(found)} связок), не подобрано {len(missing)}; "
            f"зоны поставлены {sum(zones.values())} товарам"
            + (f"; связок создано {totals['связок создано']}, удалено {totals['связок удалено']}"
               if execute else "")
        )
        self.stdout.write(f"Отчёт: {path}")

    def _load(self, source):
        if not source.startswith(("http://", "https://")):
            with open(source, "rb") as file:
                return load_catalog(file)
        with tempfile.TemporaryFile() as file:
            with requests.get(source, stream=True, timeout=(30, 600), headers={"User-Agent": "Mozilla/5.0"}) as r:
                r.raise_for_status()
                for chunk in r.iter_content(1 << 20):
                    file.write(chunk)
            file.seek(0)
            return load_catalog(file)

    def _report(self, path, found, missing, zones, totals, count):
        if not path:
            os.makedirs(settings.BASE_DIR / "logs", exist_ok=True)
            path = settings.BASE_DIR / "logs" / f"prefill_vehicles-{datetime.now():%Y%m%d-%H%M}.xlsx"
        book = Workbook()
        summary = book.active
        summary.title = "Сводка"
        for row in [("Активных товаров", count), ("С машинами из 1С (не трогаем)", totals["из 1С"]),
                    ("Подобрано по наименованию", totals["подобрано"]), ("Связок по подбору", len(found)),
                    ("Не подобрано", len(missing)), ("Товаров получат зону", sum(zones.values()))]:
            summary.append(row)
        self._sheet(book, "Подобрано", ["Артикул", "Наименование", "Марка", "Модель", "Поколение", "Годы",
                                        "Код Авито поколения"],
                    [(p.article_1C, p.name, m.make.name, m.model.name, m.generation.label,
                      f"{m.generation.year_from}–{m.generation.year_to}", m.generation.avito_id) for p, m in found])
        self._sheet(book, "Не подобрано", ["Артикул", "Наименование", "Папка марки", "Причина"],
                    [(p.article_1C, p.name, folder or "", reason) for p, folder, reason in missing])
        self._sheet(book, "Зоны", ["Зона", "Товаров"],
                    [(name, amount) for (name, _order), amount in sorted(zones.items(), key=lambda z: z[0][1])])
        book.save(path)
        return path

    @staticmethod
    def _sheet(book, title, header, rows):
        sheet = book.create_sheet(title)
        sheet.append(header)
        for row in rows:
            sheet.append(row)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        for index, _ in enumerate(header, start=1):
            sheet.column_dimensions[get_column_letter(index)].width = 60 if index == 2 else 18
