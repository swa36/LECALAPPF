"""Аудит SEO витрины по sitemap и старым адресам Битрикса. Только чтение.

Только GET, без переходов по редиректам, Basic Auth из SEO_USER и SEO_PASSWORD.
Отчёт дописывается в SEO_REPORT (по умолчанию logs/seo.jsonl рядом со скриптом).
Повторный запуск продолжает с места остановки и перепроверяет ошибки, 5xx и редиректы
без проверенной цели. Сбои 429/502/503/504 и сети повторяются с паузой; если сервер
не поднялся, обход останавливается, чтобы не нагружать его дальше.

    SEO_USER=… SEO_PASSWORD=… uv run python audit_seo.py
"""

import collections
import concurrent.futures
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from xml.etree import ElementTree

import requests
from lxml import etree, html

BASE = Path(__file__).resolve().parent
origin = os.environ.get("SEO_ORIGIN", "https://lekalappf.ru").rstrip("/")
auth = (
    (os.environ["SEO_USER"], os.environ["SEO_PASSWORD"])
    if "SEO_USER" in os.environ
    else None
)
if not origin.startswith("https://") or urlsplit(origin).path:
    raise ValueError("HTTPS origin required")

WORKERS = int(os.environ.get("SEO_WORKERS", "2"))
DELAY = float(os.environ.get("SEO_DELAY", "0.25"))
ATTEMPTS = 4  # паузы 5, 15, 45 секунд
RETRY_STATUSES = {429, 502, 503, 504}
STOP_STATUSES = {401, 403} | RETRY_STATUSES
REDIRECT_STATUSES = {301, 302, 307, 308}
IN_STOCK = "в наличии"
# Адреса из sitemap: ссылки на них проверяет основной обход, остальные — отдельный проход по ссылкам.
indexed = set()


def fetch(url):
    if not url.startswith(origin + "/"):
        raise ValueError("Unexpected origin")
    for attempt in range(ATTEMPTS):
        last = attempt == ATTEMPTS - 1
        delay = 5 * 3**attempt
        try:
            r = requests.get(url, auth=auth, allow_redirects=False, timeout=20)
        except (requests.ConnectionError, requests.Timeout):
            if last:
                raise
        else:
            if r.status_code not in RETRY_STATUSES or last:
                return r
            retry_after = r.headers.get("Retry-After", "")
            if retry_after.isdigit():
                delay = min(int(retry_after), 300)
        time.sleep(delay)


def redirect_target(r):
    """Статус адреса, куда ведёт редирект: цепочки и 404 после 301 теряют вес страницы."""
    target = urljoin(origin + "/", r.headers.get("Location", ""))
    if not target.startswith(origin + "/"):
        return "external"
    return fetch(target).status_code


def page_fields(r, result):
    doc = html.fromstring(r.content.decode())
    for field, query in {
        "title": "//title",
        "description": "//meta[@name='description']/@content",
        "h1": "//h1",
        "canonical": "//link[@rel='canonical']/@href",
        "copy": "//*[contains(concat(' ',normalize-space(@class),' '),' product-description ')]",
    }.items():
        values = doc.xpath(query)
        result[field] = (
            " ".join(
                (
                    values[0] if isinstance(values[0], str) else values[0].text_content()
                ).split()
            )
            if len(values) == 1
            else ""
        )
    result["noindex"] = (
        "noindex"
        in (
            doc.xpath("string(//meta[@name='robots']/@content)")
            + r.headers.get("X-Robots-Tag", "")
        ).lower()
    )
    result["product"] = bool(
        doc.xpath("//*[contains(concat(' ',normalize-space(@class),' '),' product-detail ')]")
    )
    links = set()
    for href in doc.xpath("//a/@href"):
        link = urljoin(r.url, href).split("#", 1)[0]
        if link.startswith(origin + "/") and link not in indexed:
            links.add(link)
    result["links"] = sorted(links)
    result["jsonld"] = []
    for data in doc.xpath("//script[@type='application/ld+json']/text()"):
        item = json.loads(data)
        if isinstance(item, dict):
            result["jsonld"].append(item.get("@type"))
        if isinstance(item, dict) and item.get("@type") == "Product":
            offer = item.get("offers") or {}
            result["offer"] = [
                offer.get(k) for k in ("price", "priceCurrency", "availability")
            ]
    price = doc.xpath("string(//*[@class='buy-bar-price'])")
    if price:
        # Видимая цена и наличие должны совпадать с Offer, иначе Google снимает расширенный сниппет.
        shown = re.sub(r"[^0-9,.]", "", price).replace(",", ".")
        result["has_price"] = bool(shown)
        stock = doc.xpath("string(//*[@class='spec-stock'])").strip().casefold()
        amount, currency, availability = result.get("offer", [None] * 3)
        result["offer_error"] = (
            (not shown and "offer" in result)
            or bool(
                shown
                and (
                    "offer" not in result
                    or currency != "RUB"
                    or float(amount or 0) != float(shown)
                    or (stock == IN_STOCK)
                    != (availability == "https://schema.org/InStock")
                )
            )
        )


def inspect(url):
    try:
        start = time.monotonic()
        r = fetch(url)
        result = {
            "url": url,
            "status": r.status_code,
            "redirect": r.headers.get("Location"),
            "ms": round((time.monotonic() - start) * 1000),
            "bytes": len(r.content),
        }
        if r.status_code in REDIRECT_STATUSES and result["redirect"]:
            result["target_status"] = redirect_target(r)
        elif r.status_code == 200:
            page_fields(r, result)
        return result
    except (
        requests.RequestException,
        ValueError,
        TypeError,
        AttributeError,
        etree.LxmlError,
    ) as exc:
        return {"url": url, "error": type(exc).__name__}
    finally:
        time.sleep(DELAY)


def complete(row):
    """Строка отчёта, которую не нужно перепроверять при повторном запуске."""
    status = row.get("status")
    if status is None or status >= 500 or status in STOP_STATUSES:
        return False
    if status == 200 and "links" not in row:  # отчёт прежнего формата: ссылки не собраны
        return False
    return not (status in REDIRECT_STATUSES and row.get("redirect") and "target_status" not in row)


def legacy_urls():
    legacy = BASE / "json" / "bitrix-catalog.json"
    if not legacy.exists():
        return []
    products = json.loads(legacy.read_text("utf8"))["products"]
    # Разделы Битрикса — префиксы адресов товаров; их ссылки тоже есть в поиске.
    sections = dict.fromkeys(
        "/".join(parts[:depth])
        for parts in (path.split("/") for path in products)
        for depth in range(1, len(parts))
    )
    return [origin + "/catalog/" + path + "/" for path in [*sections, *products]]


def print_examples(title, rows, limit=5):
    print(title, len(rows))
    for row in rows[:limit]:
        print("   ", row)


def main():
    sitemap = fetch(origin + "/sitemap.xml")
    sitemap.raise_for_status()
    urls = [
        e.text for e in ElementTree.fromstring(sitemap.content).iterfind(".//{*}loc")
    ]
    if not urls or any(not u.startswith(origin + "/") for u in urls):
        raise ValueError("Empty or mixed origin sitemap")
    print(len(urls), "URLs,", len(urls) - len(set(urls)), "duplicates", flush=True)
    indexed.update(urls)
    legacy = [u for u in dict.fromkeys(legacy_urls()) if u not in indexed]

    report = Path(os.environ.get("SEO_REPORT", BASE / "logs" / "seo.jsonl"))
    done = {}
    report.parent.mkdir(parents=True, exist_ok=True)
    if report.exists():
        for line in report.read_text("utf8").splitlines():
            row = json.loads(line)
            if complete(row):
                done[row["url"]] = row
    with (
        report.open("a", encoding="utf8") as out,
        concurrent.futures.ThreadPoolExecutor(WORKERS) as pool,
    ):
        def crawl(pending):
            for i in range(0, len(pending), 20):
                for row in pool.map(inspect, pending[i : i + 20]):
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
                    done[row["url"]] = row
                    if row.get("status") in STOP_STATUSES:
                        raise SystemExit(
                            f"Остановлено на HTTP {row['status']} после повторов: {row['url']}. "
                            "Повторный запуск продолжит с этого места."
                        )

        crawl([u for u in dict.fromkeys([*urls, *legacy]) if u not in done])
        # Ссылки со страниц на адреса вне sitemap: пагинация, служебные страницы, битые ссылки.
        found = dict.fromkeys(link for row in list(done.values()) for link in row.get("links", ()))
        crawl([u for u in found if u not in done])

    rows = [done[u] for u in indexed if u in done]
    legacy_rows = [done[u] for u in legacy if u in done]
    print(collections.Counter(r.get("status") for r in rows))
    print_examples("Errors", [r for r in rows + legacy_rows if "error" in r])
    print_examples("Sitemap URLs not 200", [r["url"] for r in rows if r.get("status") != 200])
    print_examples("Offer errors", [r["url"] for r in rows if r.get("offer_error")])
    print("Offers", collections.Counter(str(r["offer"][2]) for r in rows if "offer" in r))
    ok = [r for r in rows if r.get("status") == 200]
    print_examples(
        "Missing metadata",
        [r["url"] for r in ok if not all(r.get(k) for k in ("title", "description", "h1"))],
    )
    for field in ("title", "description", "h1", "copy"):
        groups = collections.defaultdict(list)
        for r in ok:
            if r.get(field):
                groups[r[field]].append(r["url"])
        print_examples(
            f"{field} duplicate groups",
            [(value, len(group), group[:3]) for value, group in groups.items() if len(group) > 1],
            limit=3,
        )
    print_examples(
        "canonical/index errors",
        [r["url"] for r in ok if r.get("canonical") != r["url"] or r["noindex"]],
    )
    linked = {}
    for row in done.values():
        for link in row.get("links", ()):
            linked.setdefault(link, row["url"])
    print_examples(
        "Broken links (target, status, first page)",
        [(u, done[u].get("status"), page) for u, page in linked.items()
         if u in done and (done[u].get("status") or 0) >= 400],
    )
    print_examples(
        "Product pages without Product JSON-LD",
        [r["url"] for r in ok if r.get("product") and r.get("has_price") and "Product" not in r.get("jsonld", ())],
    )
    print("Bitrix", collections.Counter(r.get("status") for r in legacy_rows))
    print_examples(
        "Bitrix without redirect",
        [(r["url"], r.get("status")) for r in legacy_rows if not r.get("redirect")],
    )
    print_examples(
        "Bitrix redirect targets not 200",
        [(r["url"], r["redirect"], r.get("target_status")) for r in legacy_rows
         if r.get("redirect") and r.get("target_status") != 200],
    )


if __name__ == "__main__":
    main()
