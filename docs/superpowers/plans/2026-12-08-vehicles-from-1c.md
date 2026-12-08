# Машины из 1С и заглушка HTTP-сервиса 1С (шаг 1 нового сайта) — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LekalaPPFShop принимает из 1С марки, модели, поколения, применяемость товаров («связки»), их фото и зоны оклейки. Пока 1С не доработана, весь HTTP-сервис 1С заменяет полноценная заглушка — отдельное приложение, которое отвечает по тем же адресам и в том же формате.

**Architecture:** Новое приложение `vehicles` (марки → модели → поколения, связки товар×поколение, фото связок и поколений) и модель `Zone` в `catalog`. Разбор новых полей ответа `products` встраивается в существующий импорт `GetData1C.set_catalog_data_stock` одной функцией `apply_vehicle_data`. Заглушка — приложение `onec_stub`: Django-вьюхи по путям HTTP-сервиса 1С (`products`, `categories`, `attributes`, `pricetypes`, `orders-in-shipping`, `product-images/{id}[?applicability=]`, `generation-images/{id}`, `zones`, `POST order`) с Basic-авторизацией. Данные — из базы сайта (товары, цены, категории, фото) плюс машины, разобранные из наименований, и сгенерированные фото. Клиентский код не знает о заглушке: переход на настоящую 1С — смена `BASE_URL_1C_HS` в `.env`.

**Tech Stack:** Django 5.2, PostgreSQL, Celery, requests, Pillow (webp и генерация картинок заглушки), `django.test.TestCase`.

**Spec:** `docs/superpowers/specs/2026-12-08-lekalappf-site-design.md` (разделы 3, 7), контракт `1c-api-openapi.yaml`, ТЗ 1С `ТЗ_1С_справочник_автомобилей_Avito.pdf` (разделы 5.1, 7, 8.4, 8.5).

## Global Constraints

- Работа в ветке от `master` (например `feature/vehicles-from-1c`), коммиты на русском.
- Тесты: `.venv/Scripts/python.exe manage.py test <app> --keepdb` (Windows). Сейчас `catalog` — 48 тестов, OK; они остаются зелёными.
- Старые поля `products` и ответ `product-images/{ref_key}` без параметра не меняются; общие фото товара (`catalog.Images`) этим планом не трогаются.
- Выгрузки на WB/Avito/Ali не используют новые поля и не меняются.
- Подстановки шаблона — фиксированный список, регистр важен: `{make}`, `{model}`, `{generation}`, `{yearFrom}`, `{yearTo}`, `{years}`.
- `{years}`: «ГодС-ГодПо», «ГодС-» если выпускается, один год если ГодС = ГодПо и поколение снято; обычный дефис. `{yearTo}` пусто, если поколение выпускается.
- `make`, `model`, `generation` в ответе — НаименованиеДляСайта; `avito_*_id` у ручных записей — `null`.
- Slug марки/модели/поколения задаётся при создании и не меняется при переименовании.
- Заглушка подключается в `urls.py` только при `ONEC_STUB_ENABLED=True` (по умолчанию `False`, на проде не включается) и требует Basic-авторизацию `LOGIN_1C`/`PASSWORD_1C`.
- Формат ответов заглушки — `1c-api-openapi.yaml` для старых методов и ТЗ 8.5 для новых; новые поля фото — `id`, `order`, `version` рядом со старыми `file_uuid`, `is_main`, `data_base64`.
- Фото связок и поколений хранятся в webp (диск прода занят на 91 %).
- Новых зависимостей не добавлять.

## Review Focus

1. Одно поколение в сотнях товаров — одна запись `Generation`, фото поколения качаются один раз на смену `version`.
2. Товар без ключа `applicability` (1С ещё старая) — существующие связки не удаляются; пустой список `[]` — удаляются все.
3. Битая запись связки (нет `generation_id` или `year_from`) пропускается с сообщением, остальные связки и сам товар сохраняются.
4. 1С переименовала марку («ВАЗ (LADA)» → «LADA») — имя обновилось, slug прежний.
5. Полный цикл «заглушка → импорт → заглушка»: повторный импорт из заглушки ничего не меняет в базе (заглушка отдаёт то, что лежит в базе, и не должна «дрейфовать»).

---

## Файлы

- Create `vehicles/`: `__init__.py`, `apps.py`, `models.py`, `admin.py`, `slugs.py`, `naming.py`, `sync.py`, `images.py`, `tasks.py`, `management/commands/sync_vehicles.py`, `tests/` (`test_models.py`, `test_naming.py`, `test_sync.py`, `test_images.py`, `test_import.py`)
- Create `onec_stub/`: `__init__.py`, `apps.py`, `urls.py`, `auth.py`, `views_catalog.py` (старые методы), `views_vehicles.py` (новые методы), `cars.py` (разбор наименований), `pictures.py` (генерация картинок), `models.py` (`StubOrder`), `transport.py` (тестовый транспорт), `tests/` (`test_catalog_contract.py`, `test_cars.py`, `test_vehicles_contract.py`, `test_order.py`, `test_roundtrip.py`)
- Create `catalog/zones.py`, `catalog/tests_zones.py`
- Modify `catalog/models.py` (Zone, `Product.zones`, `Product.site_name_template`), `catalog/admin.py`, миграции через `makemigrations`
- Modify `src/lekala_class/class_1C/ExChange1C.py` (`get_zones`, `get_applicability_images`, `get_generation_images`)
- Modify `src/lekala_class/class_1C/GetData1C.py` (`set_zones`, вызов `apply_vehicle_data`), `catalog/tasks.py` (`get_data_1C` → `set_zones`)
- Modify `lekala_ppf/settings.py` (`vehicles`, `onec_stub` в `INSTALLED_APPS`, `ONEC_STUB_ENABLED`), `lekala_ppf/urls.py`

---

### Task 1: Модели `vehicles` и зоны в `catalog`

**Files:** Create `vehicles/{__init__,apps,models,admin}.py`, `vehicles/tests/{__init__,test_models}.py`; Modify `catalog/models.py`, `catalog/admin.py`, `lekala_ppf/settings.py`

**Interfaces:**
- Produces (точные имена полей):
  - `vehicles.Make`: `name` Char(150), `avito_id` Char(20, null, unique), `slug` Slug(160, unique), `logo` Image(`vehicles/makes/`, null, blank), `sort_order` PositiveInt(default=1000); `ordering = ["sort_order", "name"]`.
  - `vehicles.CarModel`: `make` FK(Make, PROTECT, related_name=`"car_models"`), `name` Char(150), `avito_id` Char(20, null, unique), `slug` Slug(160); уникальность `(make, slug)`.
  - `vehicles.Generation`: `uuid_1C` UUID unique, `car_model` FK(CarModel, PROTECT, `"generations"`), `name` Char(150, blank=True), `avito_id` Char(20, null), `year_from`/`year_to` PositiveSmallInt, `in_production` Bool, `years` Char(20), `slug` Slug(160); уникальность `(car_model, slug)`.
  - `vehicles.Applicability`: `uuid_1C` UUID unique, `product` FK(`catalog.Product`, CASCADE, `"applicability"`), `generation` FK(Generation, PROTECT, `"applicability"`), `site_name` Text; уникальность `(product, generation)`.
  - `vehicles.ApplicabilityImage`: `applicability` FK(CASCADE, `"images"`), `file_uuid` UUID, `version` Char(64), `order` PositiveSmallInt, `is_main` Bool, `image` Image(путь `vehicles/app/<applicability.uuid_1C>/<order>_<file_uuid>.webp`); уникальность `(applicability, file_uuid)`; `ordering = ["order"]`.
  - `vehicles.GenerationImage`: то же с `generation` FK(CASCADE, `"images"`), путь `vehicles/gen/<generation.uuid_1C>/<order>_<file_uuid>.webp`.
  - `catalog.Zone`: `uuid_1C` UUID unique, `name` Char(150), `order` PositiveInt(default=1000), `slug` Slug(160, unique); `ordering = ["order", "name"]`.
  - `catalog.Product.zones` M2M(Zone, blank, related_name=`"products"`); `catalog.Product.site_name_template` Text(blank, default="").
  - `settings.ONEC_STUB_ENABLED = env.bool("ONEC_STUB_ENABLED", default=False)`.
- Админка: модели `vehicles` и `Zone` только для просмотра, кроме `Make.logo` и `Make.sort_order`.

- [ ] **Step 1: Write the failing test** `vehicles/tests/test_models.py`

```python
def test_product_generation_pair_is_unique(self):   # вторая пара product+generation -> IntegrityError
def test_car_model_slug_unique_within_make(self):   # у одной марки -> IntegrityError; у разных — можно
def test_product_has_zones_and_template(self):      # product.zones.add(zone); site_name_template == ""
```

- [ ] **Step 2: Run** `manage.py test vehicles --keepdb` — Expected: FAIL (нет приложения).
- [ ] **Step 3: Implement** модели, админку, настройки; `makemigrations vehicles catalog`.
- [ ] **Step 4: Run** `manage.py test vehicles catalog --keepdb`, `manage.py makemigrations --check --dry-run` — Expected: PASS, «No changes detected».
- [ ] **Step 5: Commit** `git commit -m "Модели марок, моделей, поколений, применяемости и зон оклейки"`

---

### Task 2: Наименование для сайта и slug

**Files:** Create `vehicles/naming.py`, `vehicles/slugs.py`, `vehicles/tests/test_naming.py`

**Interfaces:**
- Produces:
  - `format_years(year_from: int, year_to: int, in_production: bool) -> str`
  - `render_site_name(template: str, *, make: str, model: str, generation: str, year_from: int, year_to: int, in_production: bool) -> str` — неизвестные `{…}` остаются как есть.
  - `transliterate(text: str) -> str` — своя таблица кириллица → латиница («й»→«y», «х»→«kh», «ц»→«ts», «ч»→«ch», «ш»→«sh», «щ»→«shch», «ю»→«yu», «я»→«ya», «ъ»/«ь»→«»).
  - `unique_slug(model_cls, base: str, **scope) -> str` — `slugify(transliterate(base))`, пустой → `"x"`, при занятости в `scope` — `-2`, `-3`…

- [ ] **Step 1: Write the failing tests**

```python
def test_years(self):
    assert format_years(2024, 2026, True) == "2024-"
    assert format_years(2015, 2022, False) == "2015-2022"
    assert format_years(2026, 2026, False) == "2026"
def test_render_tz_examples(self):
    t = "Бронеплёнка для оклейки фар {make} {model} ({generation}) ({years})"
    assert render_site_name(t, make="AITO", model="M5", generation="I рестайлинг", year_from=2024, year_to=2026, in_production=True) \
        == "Бронеплёнка для оклейки фар AITO M5 (I рестайлинг) (2024-)"
    assert render_site_name(t, make="LADA", model="XRAY", generation="I", year_from=2015, year_to=2022, in_production=False) \
        == "Бронеплёнка для оклейки фар LADA XRAY (I) (2015-2022)"
def test_year_to_empty_in_production(self):   # "{yearFrom}-{yearTo}" -> "2024-"
def test_slugs(self):
    assert unique_slug(Make, "ВАЗ (LADA)") == "vaz-lada"
    assert unique_slug(Generation, "I рестайлинг", car_model=m) == "i-restayling"
    Make.objects.create(name="ВАЗ (LADA)", slug="vaz-lada")
    assert unique_slug(Make, "ВАЗ (LADA)") == "vaz-lada-2"
```

- [ ] **Step 2: Run** `manage.py test vehicles.tests.test_naming --keepdb` — Expected: FAIL (ImportError).
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Шаблон наименования для сайта и стабильные slug"`

---

### Task 3: Разбор `applicability` из ответа `products`

**Files:** Create `vehicles/sync.py`, `vehicles/tests/test_sync.py`

**Interfaces:**
- Consumes: Task 1, Task 2.
- Produces:
  - `sync_applicability(product: Product, items: list[dict]) -> SyncResult`; `SyncResult` — dataclass `created, updated, deleted, skipped: int`, `generations: list[Generation]` (все поколения товара после синхронизации).
  - Сопоставление: марка — по `avito_make_id`, без него — `name__iexact` среди `avito_id IS NULL`; модель — так же внутри марки; поколение — `uuid_1C = generation_id`; связка — `uuid_1C = id`.
  - Slug поколения строится от `name`, при пустом `name` — от `str(year_from)`.
  - Запись сохраняется, только если поля изменились. Связки товара, которых нет в `items`, удаляются. `transaction.atomic` на товар.
  - Расхождение `site_name` из 1С с `render_site_name(product.site_name_template, …)` — `print` с артикулом (при пустом шаблоне не сравнивается).

- [ ] **Step 1: Write the failing tests** — фикстура `AITO_ITEM` = пример ТЗ 8.5 (AITO M5 I рестайлинг, AITO M7 I рестайлинг) в `vehicles/tests/fixtures.py`; `LADA_ITEM` с `avito_make_id=None`, `make="LADA"`.

```python
def test_creates_tree_from_tz_example(self):
    r = sync_applicability(product, AITO_ITEM["applicability"])
    assert r.created == 2
    assert Make.objects.get(avito_id="17351846").name == "AITO"
    g = Generation.objects.get(avito_id="22527119")
    assert (g.name, g.year_from, g.year_to, g.in_production, g.years) == ("I рестайлинг", 2024, 2026, True, "2024-")
def test_second_run_writes_nothing(self):          # created = updated = deleted = 0
def test_missing_link_is_deleted(self):            # второй прогон только с M5 -> deleted == 1
def test_same_generation_two_products_one_row(self)
def test_make_rename_keeps_slug(self):             # "ВАЗ (LADA)" -> "LADA", тот же avito_make_id: name новый, slug "vaz-lada"
def test_manual_make_matched_case_insensitive(self):  # "KIA" и "Kia" без avito_id -> одна Make
def test_broken_entry_skipped(self):               # без generation_id -> skipped == 1, остальные созданы
```

- [ ] **Step 2: Run** `manage.py test vehicles.tests.test_sync --keepdb` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Импорт применяемости товара из ответа 1С"`

---

### Task 4: Фото связок и поколений

**Files:** Create `vehicles/images.py`, `vehicles/tasks.py`, `vehicles/tests/test_images.py`; Modify `src/lekala_class/class_1C/ExChange1C.py`

**Interfaces:**
- Consumes: Task 1.
- Produces:
  - `ExChange1C.get_applicability_images(product_uuid, applicability_uuid) -> list[dict]` — `GET product-images/{product_uuid}` с `params={"applicability": applicability_uuid}`, возвращает `images`.
  - `ExChange1C.get_generation_images(generation_uuid) -> list[dict]` — `GET generation-images/{generation_uuid}`, возвращает `images`.
  - `to_webp(raw: bytes, max_side: int = 1600, quality: int = 82) -> bytes`.
  - `sync_owner_images(owner, descriptors: list[dict], fetch: Callable[[], list[dict]]) -> bool` — `owner` — `Applicability` или `Generation`; сигнатура `{(id, version)}` совпадает с сохранённой → обновляет только `order`/`is_main`, `fetch` не вызывает, `False`; иначе `fetch`, замена файлов и записей, `True`. Пустые `descriptors` → удалить все фото владельца. В записи файла — поле `id` ответа, при отсутствии — `file_uuid`.
  - Celery: `vehicles.tasks.update_applicability_images(applicability_uuid: str, descriptors: list[dict])`, `vehicles.tasks.update_generation_images(generation_uuid: str, descriptors: list[dict])`.

- [ ] **Step 1: Write the failing tests** (картинка — `ONE_PX_PNG` из `catalog/tests.py`)

```python
def test_downloads_and_converts_to_webp(self):   # Image.open(img.image).format == "WEBP"
def test_same_signature_does_not_fetch(self):    # fetch = Mock(); второй вызов -> fetch.assert_not_called()
def test_reorder_without_download(self):         # те же id/version, другой order -> order обновлён, fetch не вызван
def test_product_images_untouched(self):         # catalog.Images товара до и после — без изменений
def test_client_sends_applicability_param(self): # session.request вызван с params={"applicability": "<uuid>"}
```

- [ ] **Step 2: Run** `manage.py test vehicles.tests.test_images --keepdb` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS; `manage.py test catalog --keepdb` — OK.
- [ ] **Step 5: Commit** `git commit -m "Фото связок и поколений из 1С в webp"`

---

### Task 5: Зоны оклейки

**Files:** Create `catalog/zones.py`, `catalog/tests_zones.py`; Modify `ExChange1C.py`, `GetData1C.py`, `catalog/tasks.py`

**Interfaces:**
- Consumes: Task 1 `Zone`, Task 2 `unique_slug`.
- Produces:
  - `ExChange1C.get_zones() -> dict` — `GET zones`, `{"value": [{"id", "name", "order"}]}`.
  - `sync_zones(records: list[dict]) -> int` — upsert по `uuid_1C = id`, обновляет `name`/`order`, slug не меняет; пустой список ничего не удаляет.
  - `set_product_zones(product, zones: list[dict]) -> None` — M2M по `id`, неизвестную зону создаёт из записи.
  - `GetData1C.set_zones()`; `get_data_1C` вызывает его после `set_category_catalog()`.

- [ ] **Step 1: Write the failing tests**

```python
def test_sync_zones_upsert_keeps_slug(self)
def test_set_product_zones_multiple(self):          # две зоны у одного товара
def test_empty_zones_response_deletes_nothing(self)
```

- [ ] **Step 2: Run** `manage.py test catalog.tests_zones --keepdb` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Справочник зон оклейки из 1С"`

---

### Task 6: Заглушка 1С — каркас и существующие методы

**Files:** Create `onec_stub/{__init__,apps,urls,auth,views_catalog,models,transport}.py`, `onec_stub/tests/{__init__,test_catalog_contract,test_order}.py`; Modify `lekala_ppf/settings.py`, `lekala_ppf/urls.py`

**Interfaces:**
- Produces:
  - URL-префикс `onec-stub/hs/prokopov/` (подключается только при `ONEC_STUB_ENABLED`); dev-настройка: `BASE_URL_1C_HS=http://127.0.0.1:8000/onec-stub/hs/prokopov/`.
  - `basic_auth_required(view)` — 401 без верных `LOGIN_1C`/`PASSWORD_1C`.
  - Методы (формы — `1c-api-openapi.yaml`, данные — база сайта):
    - `GET products?page&page_size` → `ProductsPage`; `ref_key`=`Product.uuid_1C`, `code`, `article`, `description`=`name`, `description_text`=`description`, `parent_key`=`category.uuid_1C`, `data_version`, `in_stock`=`stock`, `deletion_mark`=`is_archive`, `picture_file_key`=`main_img_uuid`, `prices` из `Prices` по `TypePrices.suffix`, `additional_attributes` из `ValueAdditionalAttributes`.
    - `GET categories`, `attributes`, `pricetypes` → `{"value": [...]}` из `Category`, `NameAdditionalAttributes`, `TypePrices`.
    - `GET orders-in-shipping` → `{"value": []}`.
    - `GET product-images/{id}` (без `applicability`) → `ProductImages` из файлов `catalog.Images`, главное — `main`; `file_uuid` = `uuid5(NS, image.name)`; 400 `INVALID_UUID` на кривой UUID.
    - `POST order` → сохраняет `StubOrder(number, body JSON, created)`; ответ `{"ref_key": uuid4}`; повтор номера → 400 `{"error": "Номер \"<номер>\" не уникально", "code": "DUPLICATE"}` (так распознаёт `ExchangeOrder1CtoMarket._already_in_1c`).
  - `NS = uuid.UUID("6f1c2a4e-1c00-4d5e-9a7b-1e2c3d4e5f60")` — общий для всех детерминированных UUID заглушки (константа в `onec_stub/__init__.py`).
  - `onec_stub.transport.route_requests_to_stub()` — контекст-менеджер для тестов: подменяет `requests.Session.request` и `requests.post` так, что запросы на `BASE_URL_1C_HS` уходят в Django test `Client` (с заголовком Basic), а ответ оборачивается в объект с `status_code`, `json()`, `raise_for_status()`.

- [ ] **Step 1: Write the failing tests**

```python
@override_settings(ONEC_STUB_ENABLED=True, BASE_URL_1C_HS="http://stub/onec-stub/hs/prokopov/")
class CatalogContractTest(TestCase):
    def test_requires_basic_auth(self):            # без авторизации -> 401
    def test_products_page_shape(self):            # ключи total/page/page_size/pages/items; товар с обязательными полями Product из yaml
    def test_client_reads_products_via_stub(self): # with route_requests_to_stub(): GetData1C().get_all_products() -> все товары базы
    def test_product_images_base64(self):          # images[0].data_base64 декодируется в байты файла catalog.Images
    def test_invalid_uuid_400(self)
def test_order_created_and_duplicate_detected(self):  # ExchangeOrder1CtoMarket(...).send_to_1c() через stub -> True; повтор -> тоже True (распознан дубль)
def test_stub_not_mounted_when_disabled(self):        # ONEC_STUB_ENABLED=False -> 404
```

- [ ] **Step 2: Run** `manage.py test onec_stub --keepdb` — Expected: FAIL.
- [ ] **Step 3: Implement.** Для `test_stub_not_mounted_when_disabled` — подключение в `urls.py` по флагу и `clear_url_caches()` + перезагрузка `lekala_ppf.urls` в тесте.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Заглушка HTTP-сервиса 1С: каталог, фото, заказ"`

---

### Task 7: Заглушка 1С — машины, зоны и фото по ТЗ

**Files:** Create `onec_stub/cars.py`, `onec_stub/pictures.py`, `onec_stub/views_vehicles.py`, `onec_stub/tests/{test_cars,test_vehicles_contract}.py`; Modify `onec_stub/views_catalog.py`, `onec_stub/urls.py`

**Interfaces:**
- Consumes: Task 2 `format_years`, `render_site_name`; Task 6 каркас, `NS`.
- Produces:
  - `ParsedCar` dataclass: `make, model, generation: str; year_from, year_to: int; in_production: bool; prefix, suffix: str`.
  - `parse_car(name: str, make_hint: str | None) -> ParsedCar | None`.
  - `stub_applicability(product: Product) -> tuple[str, list[dict]]` — `(site_name_template, applicability)`; без разобранной машины — `("", [])`.
  - В `products` у каждого товара добавляются `site_name_template`, `applicability` (поля как в ТЗ 8.5), `zones`.
  - `GET zones` → `{"value": [...]}` — дочерние категории «Готовые лекала для оклейки»: `{"id": uuid_1C, "name": name без префикса «Лекала », "order": позиция по имени}`. Зоны товара — категория второго уровня под этим корнем.
  - `GET product-images/{id}?applicability={link_id}` → фото связки; `GET generation-images/{generation_id}` → фото поколения; неизвестный id → `{"images": []}`.
  - Идентификаторы: `generation_id = uuid5(NS, f"{make}|{model}|{generation}|{year_from}".lower())`, `id связки = uuid5(NS, f"{ref_key}|{generation_id}")`, `avito_*_id = None`.
  - Фото (`onec_stub/pictures.py`, Pillow, JPEG): `generation_picture(title: str) -> bytes` — фон в цвет `#365edc`, силуэт машины, подпись «AITO M5 I рестайлинг»; `link_picture(base: bytes | None, caption: str) -> bytes` — главное фото товара (или серый фон) с плашкой «для AITO M5 (I рестайлинг)». Фото поколения — одно на каждое поколение; фото связки — два у связок, где `int(link_id.hex, 16) % 2 == 0`, у остальных нет (так проверяются оба пути: `has_images` true и false). `version = sha1(f"{owner_id}|{order}|v1").hexdigest()[:16]` — не зависит от байтов, картинка генерируется одинаково.

Алгоритм `parse_car` (сигнатурой не определяется):
1. Найти `make_hint` в `name` без учёта регистра; нет — `None`. `make` — текст как в наименовании, `prefix` — всё до него.
2. Хвостовые метки `МАТ`, `в.N`, `вар.N` (в любом порядке, повторно) уходят в `suffix`.
3. Модель — текст после марки до первой `(`; скобочные группы: `^(FL\s+)?(\d{4})-(\d{4})?$` — годы (нет второго года → выпускается, `year_to` = текущий год); первая другая группа — поколение; `FL` добавляет « рестайлинг». Нет группы с годами → `None`.
4. Марка-подсказка — категория товара, а если её уровень 3 — её родитель (дерево: зона → марка → модель).
5. `site_name_template` = `prefix + "{make} {model} " + ("({generation}) " если поколение) + "({years})" + suffix`.

- [ ] **Step 1: Write the failing tests** (наименования — настоящие, из прод-базы)

```python
def test_parse_restyling(self):
    c = parse_car("Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023)", "BMW")
    assert (c.make, c.model, c.generation, c.year_from, c.year_to, c.in_production) == ("BMW", "5-series", "VII рестайлинг", 2020, 2023, False)
def test_parse_in_production(self):
    c = parse_car("Бронеплёнка на камеры Volga K50 (I) (2026-)", "VOLGA")
    assert (c.model, c.generation, c.year_from, c.in_production) == ("K50", "I", 2026, True)
def test_parse_no_generation_group(self):   # "Плёнка на уголки передних крыльев Volkswagen T-Roc (2018-)" -> generation == ""
def test_parse_suffix_kept(self):           # "... Zeekr 007 (I) (2023-) в.2" -> suffix == " в.2"
def test_parse_none(self):                  # "Бронепленка мультимедиа Toyota Land Cruiser 200 МАТ в.1" -> None; марка не найдена -> None
def test_template_roundtrip(self):          # render_site_name(template, ...) == исходное наименование
def test_products_have_tz_fields(self):     # applicability[0] содержит все ключи примера ТЗ 8.5
def test_link_photos_and_empty(self):       # связка с фото -> 2 картинки, is_main у первой; без фото -> {"images": []}
def test_product_images_without_param_unchanged(self):  # ответ без applicability равен ответу Task 6
def test_generation_images(self)
def test_zones(self)
```

- [ ] **Step 2: Run** `manage.py test onec_stub --keepdb` — Expected: новые тесты FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `git commit -m "Заглушка 1С: применяемость, зоны, фото связок и поколений"`

---

### Task 8: Встраивание в импорт, команда `sync_vehicles`, полный цикл

**Files:** Modify `vehicles/sync.py` (`apply_vehicle_data`), `GetData1C.py`; Create `vehicles/management/commands/sync_vehicles.py`, `vehicles/tests/test_import.py`

**Interfaces:**
- Consumes: Tasks 3–7.
- Produces:
  - `apply_vehicle_data(product: Product, item: dict, async_images: bool) -> None`: сохраняет `site_name_template` (если ключ есть); `set_product_zones` (если ключ `zones` есть); `sync_applicability` (если ключ `applicability` есть, иначе связки не трогаются); для каждой связки и каждого поколения из `SyncResult.generations` запускает `update_*_images` с дескрипторами из ответа (`.delay` при `async_images`, иначе прямой вызов; ненужную закачку отсекает сигнатура в `sync_owner_images`). Исключение — `print`, импорт товара продолжается.
  - `set_catalog_data_stock`: вызов `apply_vehicle_data(product, item, async_images)` внутри `if should_refresh_details:` после доп. реквизитов.
  - `manage.py sync_vehicles` — `GetData1C().get_all_products()`, `set_zones()`, затем `apply_vehicle_data(..., async_images=False)` для каждого существующего товара без проверки `data_version`; итог «товаров: N, связок: создано X, изменено Y, удалено Z». Нужна для первой загрузки и перехода на настоящую 1С.

- [ ] **Step 1: Write the failing tests**

```python
def test_import_creates_links_when_version_changes(self):   # set_catalog_data_stock([AITO_ITEM]) -> 2 Applicability
def test_import_without_applicability_key_keeps_links(self)
def test_import_empty_applicability_deletes_links(self)
def test_vehicle_error_does_not_break_product_import(self):  # sync_applicability бросает -> цены и товар сохранены
@override_settings(ONEC_STUB_ENABLED=True, BASE_URL_1C_HS=...)
def test_full_cycle_through_stub(self):
    # товары с реальными наименованиями в базе; with route_requests_to_stub(): call_command("sync_vehicles")
    # -> связки, поколения, зоны, фото поколений созданы
    # повторный call_command("sync_vehicles") -> «создано 0, изменено 0, удалено 0», файлы фото не перезаписаны
```

- [ ] **Step 2: Run** `manage.py test vehicles --keepdb` — Expected: новые тесты FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `manage.py test --keepdb` — Expected: все PASS; `manage.py makemigrations --check --dry-run` — «No changes detected».
- [ ] **Step 5: Проверка на копии данных.** Dev с копией прод-базы, в `lekala_ppf/.env`: `ONEC_STUB_ENABLED=True`, `BASE_URL_1C_HS=http://127.0.0.1:8000/onec-stub/hs/prokopov/`. Запустить `manage.py runserver`, во втором окне `manage.py sync_vehicles`. Expected: итог с тысячами связок; в админке у BMW есть модель «5-series», у AITO M5 (если товар есть) — «I рестайлинг», 2024–2026, «выпускается»; у поколений есть сгенерированные фото.
- [ ] **Step 6: Commit** `git commit -m "Применяемость и зоны в импорте 1С, команда sync_vehicles"`
