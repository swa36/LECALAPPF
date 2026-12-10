# Фото автомобилей у марок и моделей — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** владелец загружает в админке по одному фото машины у марки и у модели; сайт показывает их там, где нет фото из 1С.

**Architecture:** поля `photo` у `Make` и `CarModel`; обработка (webp 800 px, новое имя, удаление старого файла) — в `vehicles/photos.py` и сигналах. Цепочки «откуда картинка» — в `storefront/views_cars.py`; марки получают поле `photo` в API. Фронт: плитка марки показывает фото, если нет логотипа.

**Tech Stack:** Django 5.2 + DRF + drf-spectacular, Pillow; Nuxt 4 + Vuetify 3, node --test.

**Spec:** `docs/superpowers/specs/2026-12-10-vehicle-photos-design.md`

## Global Constraints

- Фото уменьшается до 800 px по длинной стороне и сохраняется в webp: `vehicles.images.to_webp(raw, max_side=800)`.
- Старый файл при замене или очистке удаляется; имя файла новое при каждой загрузке.
- Импорт из 1С (`vehicles/sync.py`) поля `photo` не трогает.
- Модели в админке: редактируется только фото; добавлять/удалять модели нельзя.
- Цепочки картинок — строго как в таблице спеки.
- Бэкенд-тесты: `cd backend && .venv/Scripts/python.exe manage.py test <модули>`; фронт: `cd frontend && pnpm test`, `pnpm typecheck`; схема: `pnpm schema && pnpm types`.
- Коммитить только свои файлы (не `.idea/`), без `commit -a`.

## Review Focus

- Загружен не картинка / битый файл → ошибка формы, а не 500. Тест в задаче 1.
- Сохранение марки без нового фото (например, смена `sort_order` в списке) не пересжимает и не переименовывает файл. Тест в задаче 1.
- Удаление марки/модели в БД (каскад, ручное) удаляет файл фото. Тест в задаче 1.
- Файл фото пропал с диска — API не падает (используем только `.url`, без чтения файла). Покрыто: `.url` не обращается к диску.
- Повторный импорт 1С для существующей марки/модели сохраняет фото. Тест в задаче 1.

---

### Task 1: поля, обработка фото и админка

**Files:**
- Create: `backend/vehicles/photos.py`, `backend/vehicles/tests/test_photos.py`, миграция `backend/vehicles/migrations/0003_*.py`
- Modify: `backend/vehicles/models.py`, `backend/vehicles/signals.py`, `backend/vehicles/admin.py`

**Interfaces:**
- Produces: `Make.photo`, `CarModel.photo` — `ImageField(upload_to=..., blank=True, max_length=255, verbose_name='Фото автомобиля')`; пути `vehicles/makes/photos/<slug>-<8 hex>.webp`, `vehicles/models/photos/<make.slug>-<slug>-<8 hex>.webp`.
- `vehicles.photos.prepare_photo(instance) -> None` — если в `instance.photo` новый незакоммиченный файл, заменяет его на webp 800 px с новым именем; битая картинка → `ValidationError({'photo': ...})`.

- [ ] **Step 1: тесты** (`test_photos.py`, `MediaMixin` из `storefront.tests.factories`)
  - `test_photo_saved_as_webp_800`: марке сохраняют PNG 2000×1000 → файл `.webp`, `Image.open` → размер `(800, 400)`, путь начинается с `vehicles/makes/photos/`.
  - `test_model_photo_path`: у модели путь начинается с `vehicles/models/photos/` и содержит слаг марки.
  - `test_new_name_each_upload`: два сохранения подряд → разные имена, первый файл удалён с диска.
  - `test_clear_deletes_file`: `photo = None` + `save()` → файла нет.
  - `test_save_without_new_photo_keeps_file`: `make.sort_order = 5; make.save()` → имя и файл прежние.
  - `test_delete_record_deletes_file`: `CarModel.delete()` (модель без поколений) → файла нет (после `on_commit`, через `captureOnCommitCallbacks(execute=True)`).
  - `test_broken_image_rejected`: `ContentFile(b'not an image', name='x.png')` → `full_clean()` или `save()` бросает `ValidationError` с ключом `photo`.
  - `test_import_keeps_photo`: модель/марка с фото, затем `sync_applicability(product, [m5_entry()])` для той же марки/модели → фото на месте.
  - `test_admin_model_only_photo_editable`: `CarModelAdmin.get_readonly_fields` содержит `make, name, avito_id, slug`, не содержит `photo`; `has_add_permission`/`has_delete_permission` → False; список марок и моделей открывается в админке (200) с фильтром `?has_photo=yes`.
- [ ] **Step 2:** запустить `manage.py test vehicles.tests.test_photos` → FAIL (нет поля `photo`).
- [ ] **Step 3:** поля + миграция; `prepare_photo` вызывается в `save()` у обеих моделей; сигналы `pre_save` (удалить старый файл при замене/очистке — после коммита, как в `delete_image_file`) и `post_delete` (удалить файл). В админке: у марки `photo` и превью рядом с логотипом; `CarModelAdmin` — обычный `ModelAdmin`, только `photo` редактируется, превью, колонка «Фото есть» (boolean) и фильтр `HasPhotoListFilter` (`has_photo=yes|no`) у обеих.
- [ ] **Step 4:** `manage.py test vehicles` → OK.
- [ ] **Step 5:** коммит «Авто: фото машины у марки и модели в админке».

### Task 2: API — откуда берётся картинка

**Files:**
- Modify: `backend/storefront/views_cars.py`, `backend/storefront/serializers.py` (`MakeSummarySerializer.photo`), `backend/storefront/tests/test_cars.py`, другие тесты с точными словарями марок (`test_pages.py`)
- Regenerate: `frontend/openapi/storefront.yaml`, `frontend/app/types/api.d.ts`

**Interfaces:**
- Consumes: `Make.photo`, `CarModel.photo` (задача 1).
- Produces: в списке и карточке марки поле `photo: string | null`.

- [ ] **Step 1: тесты** (`test_cars.py`)
  - `test_make_photo_in_list_and_detail`: у марки фото → `photo` = `/media/vehicles/makes/photos/...webp` в `/api/v1/cars/` и `/api/v1/cars/aito/`; без фото → `null`.
  - `test_model_tile_image_chain`: модель с фото → фото модели (даже если у поколения есть фото 1С); без фото модели → фото поколения; без обоих → фото марки; ничего → `null`.
  - `test_generation_tile_and_detail_chain`: поколение с фото 1С → его фото; без → фото модели, без него → фото марки; `generation_detail.images` = `[фото модели]` / `[фото марки]` / `[]`; `seo.image` по-прежнему только из фото 1С.
- [ ] **Step 2:** запустить → FAIL.
- [ ] **Step 3:** `_photo_url(field) -> str | None`; `_make_data` добавляет `photo`; цепочки в `make_detail`, `model_detail`, `generation_detail`; `MakeSummarySerializer.photo = CharField(allow_null=True)`.
- [ ] **Step 4:** `manage.py test storefront vehicles` → OK (поправить точные словари марок, добавив `"photo": None`).
- [ ] **Step 5:** `cd frontend && pnpm schema && pnpm types`; коммит «Витрина: фото марок и моделей в API».

### Task 3: плитка марки

**Files:**
- Create: `frontend/app/utils/makeTile.ts`, `frontend/tests/makeTile.test.ts`
- Modify: `frontend/app/components/MakeTiles.vue`, фикстуры `MakeList` в тестах (`photo: null`)

**Interfaces:**
- Produces: `makeTileImage(make: {logo: string | null, photo: string | null}, unavailable: Set<string>): {src: string, kind: 'logo' | 'photo'} | null`.

- [ ] **Step 1: тесты:** логотип есть → `{src: logo, kind: 'logo'}`; логотип не загрузился (в `unavailable`) → фото; нет ни того, ни другого или оба недоступны → `null`.
- [ ] **Step 2:** `pnpm test` → FAIL.
- [ ] **Step 3:** функция; `MakeTiles.vue` показывает `img` по ней (`kind === 'photo'` — `object-fit: cover`, на всю плитку, подпись названием марки поверх снизу), иначе название текстом.
- [ ] **Step 4:** `pnpm test` и `pnpm typecheck` → OK; проверка в браузере: марка с фото без логотипа на `/cars/`.
- [ ] **Step 5:** коммит «Витрина: фото марки на плитке без логотипа».
