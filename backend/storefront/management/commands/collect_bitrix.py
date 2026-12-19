"""Однократный сбор старых ссылок до смены DNS. Продолжает с последней страницы."""
import json
import re
import time

import requests
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from lxml import html


ROOTS = (
    "/catalog/zashchitnoe_steklo_ekranov_multimedia_pribornykh_paneley_klimat_kontrolya/",
    "/catalog/gotovye_lekala_dlya_okleyki/",
)
ORIGIN = "https://lekalappf.ru"


def parse_page(content, root):
    doc = html.fromstring(content)
    products = {}
    last = 1
    for anchor in doc.xpath("//a[@href]"):
        href = anchor.get("href")
        if re.fullmatch(r"/catalog/(?:[a-z0-9_-]+/)+[0-9]+/", href):
            name = " ".join(anchor.text_content().split())
            key = href[len("/catalog/"):-1]
            # У карточки бывает несколько ссылок («Подробнее», «Купить»): название — самая длинная.
            if name and len(name) <= 500 and len(name) > len(products.get(key, "")):
                products[key] = name
        page = re.fullmatch(re.escape(root) + r"\?PAGEN_1=(\d+)", href)
        if page:
            last = max(last, int(page[1]))
    return products, last


class Command(BaseCommand):
    help = "Собрать адреса каталога Битрикса с интервалом 20 секунд, пока старый сайт работает."

    def handle(self, **options):
        path = settings.LEGACY_CATALOG
        path.parent.mkdir(parents=True, exist_ok=True)
        state = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "products": {}, "completed": {}, "last": {},
        }
        with requests.Session() as session:
            session.headers["User-Agent"] = "LEKALA-catalog-migration/1.0"
            for root in ("/", *ROOTS):
                page = state["completed"].get(root, 0) + 1
                while page <= state["last"].get(root, 1):
                    url = ORIGIN + root + (f"?PAGEN_1={page}" if page > 1 else "")
                    response = session.get(url, timeout=20, allow_redirects=False)
                    if response.status_code != 200:
                        raise CommandError(f"{url} HTTP {response.status_code}")
                    products, last = parse_page(response.content.decode("utf-8"), root)
                    if not products or last > 2000:
                        raise CommandError(f"Изменилась разметка каталога {url}")
                    state["products"].update(products)
                    state["completed"][root] = page
                    state["last"][root] = max(state["last"].get(root, 1), last)
                    temp = path.with_suffix(".tmp")
                    temp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
                    temp.replace(path)
                    self.stdout.write(f"{root} {page}/{state['last'][root]} · {len(state['products'])} URL")
                    page += 1
                    time.sleep(20)
