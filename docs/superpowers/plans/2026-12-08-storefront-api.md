# API витрины (шаг 2 нового сайта) — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** LekalaPPFShop отдаёт фронтенду всё для витрины без покупки: категории, подбор марка → модель → поколение, списки товаров, карточку товара и карточку товара под конкретную машину, поиск, главную, инфостраницы и данные для sitemap.

**Architecture:** Новое приложение `storefront` — только чтение, DRF, все адреса под `/api/v1/`. Правила «что видно на сайте» (`visibility.py`) и «какой у чего адрес на сайте» (`paths.py`) живут в одном месте каждое, и все вьюхи берут их оттуда. Адресам нужны стабильные slug: у категорий и товаров их сейчас нет, они добавляются в `catalog` и выставляются при импорте из 1С. Новое приложение `pages` хранит редактируемое из админки: инфостраницы, баннеры главной и настройки витрины (срок изготовления).

**Tech Stack:** Django 5.2, djangorestframework 3.18.3, drf-spectacular 0.30.0 (схема OpenAPI для фронтенда шага 3), PostgreSQL, `django.test.TestCase` + `rest_framework.test.APIClient`.

**Spec:** `docs/superpowers/specs/2026-12-08-lekalappf-site-design.md` (разделы 2, 5, 6 п. 2, 8 «Витрина и адреса», 8 «Покупка» про наличие, 10).

## Global Constraints

- Ветка от `master` (например `feature/storefront-api`), коммиты на русском, в конце `Co-Authored-By`.
- Тесты: `.venv/Scripts/python.exe manage.py test <app> --keepdb`. Весь набор (сейчас 190) остаётся зелёным.
- Новые зависимости — только `djangorestframework==3.18.3` и `drf-spectacular==0.30.0` с их транзитивными пакетами. Ставятся через `uv pip install --python .venv/Scripts/python.exe …` (в `.venv` нет pip) и закрепляются в `req.txt` точными версиями.
- Все адреса API — `GET` под `/api/v1/`: без авторизации и сессий, `AllowAny`, ответ только JSON. Существующие адреса (`/admin/`, `/avito/`, `/ali/`, `/onec-stub/`) не меняются.
- Импорт 1С, выгрузки WB/Avito/Ali и заглушка 1С не меняют поведения. В `catalog` новые поля только добавляются, плюс миграция данных.
- Остаток (`stock`) нигде в API не появляется. Товар всегда доступен к заказу, вместо остатка отдаётся `production_time` из настроек витрины.
- Цена — `Prices.retail_price` числом (`COERCE_DECIMAL_TO_STRING = False`). При `0` или отсутствии `Prices` — `null`. Оптовые цены — шаг 4.
- Адреса фото — относительные (`/media/…`, то есть `image.url`), без `build_absolute_uri`. SSR Nuxt обращается к бэкенду по внутреннему адресу, и абсолютные ссылки указывали бы на него.
- Адреса страниц сайта собирает только `storefront/paths.py`:
  - категория — `/catalog/<slug_path>/`;
  - марка — `/cars/<make>/`, модель — `/cars/<make>/<model>/`, поколение — `/cars/<make>/<model>/<generation>/`;
  - товар — `/product/<slug>/`;
  - товар под машину — `/cars/<make>/<model>/<generation>/<product-slug>/`;
  - инфостраница — `/info/<slug>/`.
- Пути API повторяют адреса сайта под `/api/v1/`, только у категории путь без `/catalog/` (`/api/v1/categories/<slug_path>/`).
- Видимость — только `storefront/visibility.py`. Товар виден, если `is_archive=False` и его категория со всеми предками не скрыта (`Category.show_on_site=False` скрывает и всё поддерево). Невидимый товар нигде не участвует: списки, счётчики, поиск, подбор, sitemap.
- Каждая сортировка в списках заканчивается на `pk`.
- Ответы описаны сериализаторами. `manage.py spectacular --validate --fail-on-warn` проходит без ошибок и предупреждений.

## Review Focus

1. 1С удалила связку товара с поколением, а адрес страницы «товар под машину» уже в поиске. Ожидается 404 с `product_path` общей страницы товара, чтобы фронтенд сделал 301. Тест `test_removed_link_404_points_to_product` в задаче 7.
2. Товар ушёл в архив (`is_archive`) или в категорию «Удалено(архив)». Ожидается 410 на его карточках, его нет в списках, счётчиках, поиске, sitemap; марка, у которой остались только такие товары, пропадает из подбора. Тесты `test_archived_product_gone`, `test_hidden_category_product_gone` (задача 7), `test_make_with_only_hidden_products_absent` (задача 5).
3. Товар без связок (сейчас таких большинство из ~6 600) открывается общей страницей с рабочим наименованием, есть в списках категорий и в поиске и отсутствует на страницах машин. Тесты `test_product_without_links` (задача 7), `test_search_finds_product_without_links` (задача 8).
4. В названиях 1С пишут то «Плёнка», то «Пленка», покупатель — в любом регистре и падеже («плёнку на фары»). Поиск должен находить оба написания. Тест `test_search_yo_case_and_endings` (задача 8).
5. Список на 24 карточки не делает запрос на каждую карточку, а товар на границе страниц при одинаковой цене не повторяется и не пропадает. Тесты `test_list_query_count`, `test_equal_prices_stable_pages` (задача 6).

---

## Файлы

- Create `storefront/`:
  - `__init__.py`, `apps.py`, `urls.py`;
  - `paths.py`, `visibility.py`, `pagination.py`;
  - `serializers.py` (карточки и вложенные объекты);
  - `views_categories.py`, `views_cars.py`, `views_products.py`, `views_search.py`, `views_pages.py` (инфостраницы, главная, sitemap);
  - `search.py`;
  - `tests/`: `factories.py`, `test_schema.py`, `test_paths.py`, `test_categories.py`, `test_cars.py`, `test_products.py`, `test_card.py`, `test_search.py`, `test_pages.py`.
- Create `pages/`: `__init__.py`, `apps.py`, `models.py` (`StaticPage`, `Banner`, `SiteSettings`), `admin.py`, миграции.
- Create `catalog/site_slugs.py` (slug категорий и товаров, пути категорий), `catalog/tests_site_slugs.py`.
- Modify:
  - `catalog/models.py`: `Category.slug`, `Category.slug_path`, `Category.show_on_site`, `Product.slug`, `NameAdditionalAttributes.show_on_site`, `save()` у `Category` и `Product`;
  - `catalog/admin.py`: новые поля редактируемые;
  - миграции `catalog`: поля и заполнение данных;
  - `vehicles/slugs.py`: `unique_slug(..., max_length=160)`;
  - `src/lekala_class/class_1C/GetData1C.py`: в конце `set_category_catalog` вызывается `refresh_category_paths()`;
  - `lekala_ppf/settings.py`: `rest_framework`, `drf_spectacular`, `storefront`, `pages`, `REST_FRAMEWORK`, `SPECTACULAR_SETTINGS`;
  - `lekala_ppf/urls.py`;
  - `req.txt`.

---

### Task 1: Каркас API и схема OpenAPI

**Files:** Create `storefront/{__init__,apps,urls,pagination}.py`, `storefront/tests/{__init__,test_schema}.py`; Modify `lekala_ppf/settings.py`, `lekala_ppf/urls.py`, `req.txt`

**Interfaces:**
- Produces:
  - `path('api/v1/', include('storefront.urls', namespace='storefront'))`;
  - `GET /api/v1/schema/` — `SpectacularAPIView`: при `DEBUG` открыта всем, иначе только `is_staff` через сессию админки;
  - `storefront.pagination.StorefrontPagination` (`PageNumberPagination`): `page_size=24`, `page_size_query_param="page_size"`, `max_page_size=96`. Метод `get_paginated_response(data, **extra)` отдаёт `{"count", "page", "pages", "results", **extra}`. `get_paginated_response_schema` описывает то же самое.
- Settings:
  - `REST_FRAMEWORK`: `DEFAULT_AUTHENTICATION_CLASSES=[]`, `DEFAULT_PERMISSION_CLASSES=["rest_framework.permissions.AllowAny"]`, `DEFAULT_RENDERER_CLASSES=["rest_framework.renderers.JSONRenderer"]`, `DEFAULT_SCHEMA_CLASS="drf_spectacular.openapi.AutoSchema"`, `COERCE_DECIMAL_TO_STRING=False`, `UNAUTHENTICATED_USER=None`;
  - `SPECTACULAR_SETTINGS`: `TITLE="LEKALA PPF — API витрины"`, `VERSION="1"`, `SERVE_INCLUDE_SCHEMA=False`, `SCHEMA_PATH_PREFIX="/api/v1/"`, `SERVE_AUTHENTICATION=["rest_framework.authentication.SessionAuthentication"]`, `SERVE_PERMISSIONS` = `AllowAny` при `DEBUG`, иначе `IsAdminUser`.

- [ ] **Step 1: Поставить зависимости.** Команда `uv pip install --python .venv/Scripts/python.exe djangorestframework==3.18.3 drf-spectacular==0.30.0`. В `req.txt` по алфавиту добавить эти два пакета и транзитивные, которые покажет `uv pip freeze --python .venv/Scripts/python.exe`: `attrs`, `inflection`, `jsonschema`, `jsonschema-specifications`, `pyyaml`, `referencing`, `rpds-py`, `uritemplate`.
- [ ] **Step 2: Тест.** `storefront/tests/test_schema.py`:
  - `test_schema_valid_without_warnings` — `call_command("spectacular", "--validate", "--fail-on-warn", "--file", <tmp>)` не бросает исключений;
  - `test_schema_closed_for_anonymous_on_prod` — с `override_settings(DEBUG=False)` анонимный `GET /api/v1/schema/` получает 403. `SERVE_PERMISSIONS` читается при импорте, поэтому разрешение проверяется в самой вьюхе: подкласс `SpectacularAPIView` с `get_permissions()` по `settings.DEBUG`.
- [ ] **Step 3:** Запустить `manage.py test storefront --keepdb`. Ожидается: FAIL/ERROR (нет приложения).
- [ ] **Step 4: Реализация.** Settings, urls, пагинация, вьюха схемы.
- [ ] **Step 5:** Запустить `manage.py test storefront --keepdb`. Ожидается: OK. Затем полный набор — OK.
- [ ] **Step 6: Коммит.** `Каркас API витрины /api/v1/ и схема OpenAPI`

### Task 2: Slug и пути категорий и товаров, правила видимости и адресов

**Files:** Create `catalog/site_slugs.py`, `catalog/tests_site_slugs.py`, `storefront/{paths,visibility}.py`, `storefront/tests/{factories,test_paths}.py`; Modify `catalog/models.py`, `catalog/admin.py`, `vehicles/slugs.py`, `GetData1C.set_category_catalog`, миграции `catalog`

**Interfaces:**
- Produces (поля):
  - `Category.slug` — SlugField(160, blank, default ""), уникален среди детей одного родителя;
  - `Category.slug_path` — CharField(500, null, unique), slug предков и свой через `/`;
  - `Category.show_on_site` — Bool(default=True, «Показывать на сайте»);
  - `Product.slug` — SlugField(100, null, unique);
  - `NameAdditionalAttributes.show_on_site` — Bool(default=False, «Показывать в карточке на сайте»).
- Produces (`catalog/site_slugs.py`):
  - `product_slug(product, Product=None) -> str` — `unique_slug(Product, product.name, max_length=80)`;
  - `category_slug(category, Category=None) -> str` — уникален среди детей родителя;
  - `refresh_category_paths(Category=None) -> int` — проставляет пустые slug и пересчитывает `slug_path` сверху вниз по `level`, возвращает число изменённых записей.
  - Параметр `Category`/`Product` нужен миграции, чтобы передать историческую модель. По умолчанию берётся модель из `catalog.models`.
- Produces (сохранение):
  - `Category.save()` ставит `slug`, если он пуст, и `slug_path` от родителя;
  - `Product.save()` ставит `slug`, если он пуст;
  - slug не меняется при переименовании.
- Produces (`vehicles/slugs.py`): `unique_slug(model_cls, base, max_length=160, **scope)` обрезает корень до `max_length` по последнему `-` и оставляет место под суффикс `-N`.
- Produces (`storefront/visibility.py`):
  - `hidden_category_ids() -> set[int]` — категории с `show_on_site=False` и всё их поддерево, по MPTT `tree_id/lft/rght`;
  - `visible_products() -> QuerySet[Product]`;
  - `visible_links() -> QuerySet[Applicability]` — связки видимых товаров;
  - `is_visible(product) -> bool`.
- Produces (`storefront/paths.py`): `category_path(category)`, `make_path(make)`, `model_path(car_model)`, `generation_path(generation)`, `product_path(product)`, `link_path(link)`, `page_path(page)`. Форматы — в Global Constraints.
- Produces (`storefront/tests/factories.py`, ими пользуются все следующие задачи):
  - `category(name, parent=None, show=True)`;
  - `product(name, category=None, price=1000, archive=False, images=0)` — с `Prices`; `images` — сколько PNG создать в `catalog.Images`, первое `main=True`;
  - `link(product, make="AITO", model="M5", generation="I", year_from=2023, year_to=2026, in_production=True, site_name=None, images=0, generation_images=0)` — создаёт или берёт Make/CarModel/Generation по названию;
  - `MediaMixin` — временный `MEDIA_ROOT`.

- [ ] **Step 1: Тесты.**
  - `catalog/tests_site_slugs.py`:
    - `test_category_slug_unique_among_siblings` — два «TOYOTA» под разными родителями получают `toyota` и `toyota`, а `slug_path` — `…/fary/toyota` и `…/stoyki/toyota`;
    - `test_category_path_follows_parent_move` — после переноса родителя и `refresh_category_paths()` путь потомка новый, slug прежний;
    - `test_product_slug_from_name_truncated` — `Product(name="Плёнка для оклейки фар BMW 5-series (VII) (FL 2020-2023) …")`: slug длиной ≤ 80 начинается с `plenka-dlya-okleyki-far-bmw-5-series`, у второго такого же — суффикс `-2`;
    - `test_slug_kept_on_rename`;
    - `test_import_refreshes_category_paths` — `GetData1C.set_category_catalog` через `patch(get_category)` заполняет `slug_path`.
  - `storefront/tests/test_paths.py`:
    - `test_paths_format` — по одному `assert` на каждую функцию `paths.py`;
    - `test_hidden_category_hides_subtree`;
    - `test_archive_not_visible`;
    - `test_visible_links_follow_product_visibility`.
- [ ] **Step 2:** Запустить тесты. Ожидается: ERROR (нет полей и модулей).
- [ ] **Step 3: Поля и миграции.**
  - Поля и `save()`, затем `makemigrations catalog`.
  - Затем отдельная миграция данных `fill_site_slugs`:
    - вызывает `refresh_category_paths(Category)` и `product_slug` для каждого товара без slug;
    - ставит `show_on_site=False` корневой категории «Удалено(архив)»;
    - ставит `NameAdditionalAttributes.show_on_site=True` для `slug_name` из списка `material`, `thickness`, `сoverage_1`, `color`, `waranty`, `type`, `position_install`, `location_detail`, `equipment`. Внимание: в `сoverage_1` первая буква кириллическая «с», так в базе.
  - Обратная миграция данных — `noop`.
- [ ] **Step 4: Код.**
  - `site_slugs.py`, `visibility.py`, `paths.py`, фабрики;
  - вызов `refresh_category_paths()` в конце `set_category_catalog`;
  - в админке `show_on_site` и `slug` видны, `show_on_site` редактируется.
- [ ] **Step 5:** Запустить `manage.py test catalog storefront vehicles --keepdb`, затем `makemigrations --check`. Ожидается: OK и `No changes detected`.
- [ ] **Step 6: Коммит.** `Адреса категорий и товаров, правила видимости на сайте`

### Task 3: Приложение `pages` — инфостраницы, баннеры, настройки витрины

**Files:** Create `pages/*`, `storefront/views_pages.py` (часть инфостраниц), `storefront/tests/test_pages.py`; Modify settings, `storefront/urls.py`

**Interfaces:**
- Produces (модели):
  - `pages.StaticPage`: `slug` Slug(unique), `title` Char(255), `content` Text (HTML из админки), `meta_description` Char(300, blank), `is_published` Bool(default True), `show_in_menu` Bool(default False), `menu_order` PositiveInt(default 100), `updated_at` auto_now; `ordering = ["menu_order", "title"]`.
  - `pages.Banner`: `title` Char(150), `subtitle` Char(300, blank), `image` Image(`pages/banners/`), `link` Char(300, blank), `order` PositiveInt(default 100), `is_active` Bool(default True); `ordering = ["order", "pk"]`.
  - `pages.SiteSettings` — одна запись, `pk=1`: `production_time` Char(200, default «Изготавливаем под заказ»), `load()` classmethod через `get_or_create(pk=1)`. В админке нельзя добавить вторую запись и нельзя удалить.
- Produces (API):
  - `GET /api/v1/pages/` — `[{slug, title, path}]`, только `is_published` и `show_in_menu`;
  - `GET /api/v1/pages/<slug>/` — `{slug, title, content, seo}`, неопубликованная → 404.
  - `seo` во всех ответах API — `{title, description, canonical}`, где `canonical` — путь сайта. Суффикс бренда в title добавляет фронтенд.

- [ ] **Step 1: Тесты.**
  - `test_page_detail` — содержимое, `seo.canonical == "/info/dostavka/"`;
  - `test_unpublished_page_404`;
  - `test_menu_lists_only_menu_pages_in_order`;
  - `test_site_settings_singleton` — `load()` дважды → одна запись.
- [ ] **Step 2:** Запустить. Ожидается: ERROR.
- [ ] **Step 3: Реализация.** Модели, админка, миграция `pages.0001`, вьюхи, урлы. Схема описывается через `@extend_schema` с сериализаторами.
- [ ] **Step 4:** Запустить `manage.py test pages storefront --keepdb`. Ожидается: OK.
- [ ] **Step 5: Коммит.** `Инфостраницы, баннеры и настройки витрины`

### Task 4: Категории

**Files:** Create `storefront/views_categories.py`, `storefront/tests/test_categories.py`; Modify `storefront/urls.py`, `storefront/serializers.py`

**Interfaces:**
- Consumes: `visible_products`, `hidden_category_ids`, `category_path`.
- Produces:
  - `GET /api/v1/categories/` — дерево `[{name, slug, path, count, children: [...]}]`. Только видимые категории с `count > 0`. `count` — видимые товары поддерева. Считается одним запросом по `category_id` и суммируется по дереву в Python.
  - `GET /api/v1/categories/<path:slug_path>/` — `{name, path, count, breadcrumbs: [{name, path}], children: [{name, path, count}], seo}`. Нет такой категории, она скрыта или пуста → 404.
  - `storefront.serializers.CrumbSerializer` `{name, path}` используется во всех хлебных крошках.

- [ ] **Step 1: Тесты.**
  - `test_tree_counts_include_descendants`;
  - `test_empty_and_hidden_categories_absent`;
  - `test_detail_breadcrumbs_and_children` — для `gotovye-lekala/fary/toyota` крошки идут от корня, сама категория последняя;
  - `test_unknown_path_404`;
  - `test_tree_query_count` — `assertNumQueries(≤ 3)`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить. Ожидается: OK.
- [ ] **Step 5: Коммит.** `API витрины: категории`

### Task 5: Подбор по машине

**Files:** Create `storefront/views_cars.py`, `storefront/tests/test_cars.py`; Modify `storefront/urls.py`, `storefront/serializers.py`

**Interfaces:**
- Consumes: `visible_links`, пути марки, модели и поколения.
- Produces:
  - `GET /api/v1/cars/` — `[{name, slug, path, logo, count}]`, только марки с `count > 0`, порядок `sort_order, name`. `count` — число видимых связок. `logo` — относительный URL или `null`.
  - `GET /api/v1/cars/<make>/` — `{name, path, logo, breadcrumbs, models: [{name, path, image, count}], seo}`. `image` — главное фото самого нового поколения модели, у которого фото есть.
  - `GET /api/v1/cars/<make>/<model>/` — `{name, path, breadcrumbs, generations: [{title, years, path, image, count}], seo}`, порядок `-year_from`.
  - `GET /api/v1/cars/<make>/<model>/<generation>/` — `{title, years, path, images: [url], breadcrumbs, seo}`.
  - Заголовок поколения: `generation_title(gen) -> str` = `f"{gen.name} {gen.years}".strip()` в `serializers.py`.
  - Полное имя машины: `vehicle_title(gen) -> str` = `f"{make} {model} {generation_title}"`.
  - Заголовок страницы поколения в `seo.title` — `vehicle_title`.
  - Неизвестный slug или ни одной видимой связки → 404.

- [ ] **Step 1: Тесты.**
  - `test_makes_with_counts`;
  - `test_make_with_only_hidden_products_absent` (Review Focus 2) — у марки одна связка с архивным товаром: её нет в `/cars/`, а `/cars/<make>/` отвечает 404;
  - `test_models_and_generations_order_and_images`;
  - `test_generation_detail_titles` — `vehicle_title == "AITO M5 I 2023-"` для поколения с `name="I"`, `years="2023-"`;
  - `test_unknown_slug_404`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить. Ожидается: OK.
- [ ] **Step 5: Коммит.** `API витрины: подбор марка → модель → поколение`

### Task 6: Списки товаров

**Files:** Create `storefront/views_products.py` (список), `storefront/tests/test_products.py`; Modify `storefront/serializers.py`, `storefront/urls.py`

**Interfaces:**
- Consumes: `visible_products`, `visible_links`, `StorefrontPagination`, все пути.
- Produces (карточки, `storefront/serializers.py`):
  - `ProductCardSerializer` (Product) и `LinkCardSerializer` (Applicability) с одинаковыми полями: `{kind, path, name, article, price, image, vehicle}`.
    - `kind` — `"product"` или `"link"`.
    - `name` у связки — `site_name`.
    - `image` у связки — главное фото связки, иначе главное фото товара, иначе `null`.
    - `vehicle` у связки — `{title, path}` поколения, у товара — `null`.
  - В схеме список описан `PolymorphicProxySerializer(component_name="Card", resource_type_field_name="kind")`.
  - Хелперы `card_queryset_products(qs)` и `card_queryset_links(qs)` с `select_related`/`prefetch_related`: цены, фото, поколение → модель → марка.
- Produces (`GET /api/v1/products/`):
  - Параметры: `category=<slug_path>`, `make`, `model`, `generation`, `zone=<slug>`, `ordering=name|price|-price` (по умолчанию `name`), `page`, `page_size`.
  - Если задан `make` (и уточнения), в списке связки, иначе товары. При `category` вместе с машиной связки дополнительно фильтруются по категории товара.
  - `model` без `make` или `generation` без `model` → 400. Неизвестная категория, марка, модель, поколение или зона → 404. Неверный `ordering` → 400. Страница за пределами → 404.
  - Ответ — пагинация плюс `facets: {zones: [{slug, name, count}]}`. Счётчики зон считаются по текущей выборке без фильтра `zone`, порядок `Zone.order`, зоны с нулём не отдаются.
  - Сортировка `name` — по `name` у товара и по `site_name` у связки. `price` — по `retail_price`, товары без цены в конце. Всегда дополнительно по `pk`.

- [ ] **Step 1: Тесты.**
  - `test_category_list_includes_descendants_products`;
  - `test_car_filter_returns_link_cards` — `name == site_name`, `path == "/cars/aito/m5/i/<slug>/"`;
  - `test_link_image_falls_back_to_product_image`;
  - `test_zone_filter_and_facets`;
  - `test_no_stock_in_cards` — `"stock"` нет ни в одной карточке;
  - `test_zero_price_is_null`;
  - `test_bad_params` — 400 и 404 по списку выше;
  - `test_list_query_count` (Review Focus 5) — 24 товара с фото и ценой: `assertNumQueries(≤ 8)` и для товаров, и для связок;
  - `test_equal_prices_stable_pages` (Review Focus 5) — 30 товаров с одной ценой, `ordering=price`, `page_size=7`: объединение всех страниц — ровно 30 разных `path`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить `manage.py test storefront --keepdb`. Ожидается: OK. Проверка схемы (`test_schema`) тоже проходит.
- [ ] **Step 5: Коммит.** `API витрины: списки товаров и связок с фильтрами по категории, машине и зоне`

### Task 7: Карточка товара и карточка под машину

**Files:** Modify `storefront/views_products.py`, `storefront/serializers.py`, `storefront/urls.py`; Create `storefront/tests/test_card.py`

**Interfaces:**
- Consumes: `is_visible`, пути, `SiteSettings.load()`, `vehicle_title`, карточки задачи 6.
- Produces (`GET /api/v1/products/<slug>/` и `GET /api/v1/cars/<make>/<model>/<generation>/<product_slug>/`):
  - Ответ: `{kind, slug, path, name, article, price, description, production_time, images: [{url, alt}], category: {name, path} | null, breadcrumbs, zones: [{slug, name}], attributes: [{name, value}], video_url, vehicles: [{title, path}], vehicle, seo}`.
  - Общая страница товара: `kind="product"`, `name` — `product.name`, `vehicle=null`, крошки — категории.
  - Страница под машину: `kind="link"`, `name` — `site_name`, `vehicle = {make: {name, path}, model: {name, path}, generation: {title, path}}`, крошки — марка, модель, поколение. В `images` сначала фото связки по `order`, затем фото товара (главное первым).
  - `vehicles` — все видимые связки товара, порядок марка, модель, `-year_from`.
  - `attributes` — только атрибуты с `show_on_site=True`, значение очищено от пробелов и табуляций, пустые пропускаются.
  - `video_url` — значение атрибута с именем `URL`, иначе `category.video_instruction_url`, иначе `null`.
  - `seo`: `title` — `name`; `description` — первые 160 символов описания по границе слова, при пустом описании — `name`; `canonical` — `path`.
  - Ошибки:
    - товара с таким slug нет → 404;
    - товар невидим → 410 `{"detail": "Товар снят с продажи"}`;
    - товар видим, но связки по этим slug машины нет → 404 `{"detail": "Не найдено", "product_path": "/product/<slug>/"}`.

- [ ] **Step 1: Тесты.**
  - `test_product_without_links` (Review Focus 3) — рабочее наименование, `vehicles == []`, крошки по категориям;
  - `test_link_card_name_images_order` — имя из `site_name`, первые фото — связки;
  - `test_vehicles_list_all_links`;
  - `test_attributes_whitelist_and_trim` — «Спереди\t\t» отдаётся как «Спереди», «Вес брутто» не отдаётся;
  - `test_video_url_from_attribute_then_category`;
  - `test_production_time_from_settings`;
  - `test_archived_product_gone` (Review Focus 2) — 410 на обеих карточках;
  - `test_hidden_category_product_gone` — то же для товара в «Удалено(архив)»;
  - `test_removed_link_404_points_to_product` (Review Focus 1);
  - `test_card_query_count` — `assertNumQueries(≤ 12)`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация. Ответы 404 и 410 описываются в схеме через `@extend_schema(responses=…)`, иначе `test_schema` упадёт на предупреждении.
- [ ] **Step 4:** Запустить. Ожидается: OK.
- [ ] **Step 5: Коммит.** `API витрины: карточка товара и карточка под машину`

### Task 8: Поиск

**Files:** Create `storefront/search.py`, `storefront/views_search.py`, `storefront/tests/test_search.py`; Modify `storefront/urls.py`

**Interfaces:**
- Consumes: `visible_products`, `visible_links`, карточки задачи 6, пагинация.
- Produces (`storefront/search.py`):
  - `STOP_WORDS = {"для", "на", "в", "во", "и", "с", "со", "по", "к", "от", "под"}`;
  - `normalize_query(q: str) -> list[str]`:
    - нижний регистр, `ё → е`, слова по `[^\w]+`;
    - стоп-слова выбрасываются;
    - слова короче 2 символов выбрасываются, если в них нет цифры;
    - не больше 8 слов.
  - `stem(word) -> str` — для кириллического слова длиной от 4 букв отрезает до 2 конечных букв из `аеиоуыэюяйь`, оставляя не меньше 3 букв («плёнку» → «пленк», «фары» → «фар»). Латиницу и слова с цифрами не трогает.
  - `word_regex(word) -> str` — `re.escape(stem(word))`, где каждая `е` заменена на `[её]`; для `iregex`.
  - `search_items(words) -> list[Applicability | Product]`:
    - связки видимых товаров плюс видимые товары без связок;
    - каждое слово должно совпасть хотя бы с одним полем. Для связки поля: `site_name`, `product.article_1C`, `product.code_1C`, `product.category.name`, марка, модель. Для товара: `name`, `article_1C`, `code_1C`, `category.name`;
    - порядок: точное совпадение артикула (без регистра) первым, затем по имени, затем по `pk`.
  - `search_vehicles(words) -> list[dict]` — до 10 элементов `{kind: "make" | "model", name, path}`, только с видимыми связками:
    - марки, у которых название начинается с одного из слов;
    - модели этих марок, у которых название начинается с другого слова;
    - если модели нашлись, отдаются только они, иначе марки.
- Produces (`GET /api/v1/search/?q=`): пагинация `{count, page, pages, results: [Card]}` плюс `query`, `vehicles`. Если после нормализации слов не осталось → 200, пустые `results` и `vehicles`.

- [ ] **Step 1: Тесты.**
  - `test_normalize_and_stem` — табличный: `"Плёнку на фары AITO M5"` → `["пленку", "фары", "aito", "m5"]`; `stem("пленку") == "пленк"`; `stem("m5") == "m5"`;
  - `test_search_yo_case_and_endings` (Review Focus 4) — находится и «Плёнка…», и «Пленка…» по запросу «пленку»;
  - `test_search_returns_link_for_car_query` — «фары aito m5» даёт связку M5, а не M7 того же товара;
  - `test_search_finds_product_without_links` (Review Focus 3);
  - `test_exact_article_first`;
  - `test_search_skips_hidden`;
  - `test_vehicle_suggestions` — «aito m5» → `[{"kind": "model", "name": "M5", …}]`; «aito» → марка; «фары» → `[]`;
  - `test_empty_query`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация. Отбор делается двумя запросами (`Q` с `iregex`), объединение и пагинация — в Python. На ~6 200 связках и ~1 000 товаров без связок это допустимо.
- [ ] **Step 4:** Запустить. Ожидается: OK.
- [ ] **Step 5: Коммит.** `API витрины: поиск по товарам, артикулам и машинам`

### Task 9: Главная и sitemap

**Files:** Modify `storefront/views_pages.py`, `storefront/urls.py`, `storefront/tests/test_pages.py`

**Interfaces:**
- Consumes: `Banner`, марки из задачи 5 (тот же сериализатор и запрос), видимость и пути.
- Produces:
  - `GET /api/v1/home/` — `{banners: [{title, subtitle, image, link}], makes: [как в /cars/]}`, только активные баннеры.
  - `GET /api/v1/sitemap/` — `{categories: [path], cars: [path], products: [path], links: [path], pages: [path]}`:
    - только видимое и непустое; `cars` — марки, модели и поколения с видимыми связками; `pages` — опубликованные;
    - ответ собирается через `values_list`, без создания моделей.

- [ ] **Step 1: Тесты.**
  - `test_home_banners_and_makes`;
  - `test_sitemap_contains_visible_only` — архивный товар, его связка и опустевшая марка отсутствуют;
  - `test_sitemap_query_count` — `assertNumQueries(≤ 10)` при любом числе товаров.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить полный набор и `manage.py spectacular --validate --fail-on-warn --file <tmp>`. Ожидается: OK без предупреждений.
- [ ] **Step 5: Ручная проверка на локальной копии базы.**
  - Поднять `runserver` и пройти `/api/v1/cars/`, одну марку, модель, поколение, карточку под машину, общую карточку, `/api/v1/search/?q=пленка фары chery tiggo`, `/api/v1/sitemap/`.
  - Записать в ledger время ответа sitemap и списка на 24 карточки. Ориентир — меньше 1 с на копии базы. Если больше — записать ruling о кэше, сам кэш вне этого плана.
- [ ] **Step 6: Коммит.** `API витрины: главная и данные для sitemap`
