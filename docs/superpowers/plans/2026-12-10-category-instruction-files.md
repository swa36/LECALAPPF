# Файлы инструкций раздела в галерее товара — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** к разделу каталога в админке прикладываются файлы инструкций (PDF/DOC/DOCX); карточка товара
показывает файлы ближайшего раздела с файлами — миниатюрой в галерее и вкладкой «Файлы для скачивания»
в полноэкранном просмотре.

**Architecture:** модель `catalog.CategoryDocument` + вложенная таблица в `CategoryAdmin`; выбор файлов —
функция в `storefront/documents.py` по пути предков, как `category_instruction` для видео; поле
`documents` в ответе карточки; на фронте `ImageLightbox` получает вкладки, `ProductGallery` — миниатюру.

**Tech Stack:** Django 5.2 + DRF + drf-spectacular, Nuxt 4 + Vuetify 3, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-10-category-instruction-files-design.md`

## Global Constraints

- Расширения файлов: `pdf`, `doc`, `docx`; размер — не больше 20 МБ.
- Хранение: `category_docs/<category id>/<имя файла>` в `MEDIA_ROOT`.
- Пустое `name` — имя файла без расширения.
- Наследование: первый раздел с файлами по пути от раздела товара к корню; файлы разных уровней не смешиваются.
- Подписи на сайте: вкладки «Фото N», «Видео N», «Файлы для скачивания N»; миниатюра — «Файлы».
- Тесты бэкенда: `cd backend && .venv/Scripts/python.exe manage.py test <модуль>`; фронта: `cd frontend && pnpm test`, `pnpm typecheck`.
- Схема и типы после правки API: `cd frontend && pnpm schema && pnpm types`.
- Коммиты — на `feature/vehicles-from-1c`, только свои файлы (не `git commit -a`: в рабочей папке есть чужие правки `.idea`).

## Review Focus

- Файл записи есть в базе, но удалён с диска — карточка не падает, файл пропускается (тест в задаче 2).
- У подраздела свои файлы, у родителя другие — показываются только файлы подраздела (тест в задаче 2).
- Товар без категории — `documents: []` (тест в задаче 2).
- Имя файла кириллицей с пробелами — ссылка открывается, название читаемое (тест в задаче 2: `url` закодирован, `name` по-русски).
- У товара нет фото, но есть файлы — миниатюра «Файлы» есть, просмотр открывается сразу на файлах (проверка в задаче 4).

---

### Task 1: Модель, админка, удаление файлов

**Files:**
- Modify: `backend/catalog/models.py` (после `Category`)
- Modify: `backend/catalog/admin.py:73-76`
- Create: `backend/catalog/migrations/0011_categorydocument.py` (makemigrations)
- Test: `backend/catalog/tests_category_documents.py`

**Interfaces:**
- Produces: `CategoryDocument(category, file, name, order)`, `related_name="documents"`, `Meta.ordering = ["order", "pk"]`;
  свойство `CategoryDocument.title -> str` (name или имя файла без расширения);
  `catalog.models.MAX_CATEGORY_DOCUMENT_SIZE = 20 * 1024 * 1024`.

- [ ] **Step 1: Тесты** (`MediaMixin` из `storefront.tests.factories`, категории через `category()` оттуда же):
  - `test_title_falls_back_to_file_name` — файл `Инструкция фары.pdf`, `name=""` → `title == "Инструкция фары"`; при `name="Раскладка"` → `"Раскладка"`.
  - `test_rejects_other_extensions` — `full_clean()` на `.exe` бросает `ValidationError` с ключом `file`.
  - `test_rejects_files_over_20_mb` — файл 20 МБ + 1 байт → `ValidationError` по `file`; ровно 20 МБ — без ошибки.
  - `test_file_removed_with_record_and_on_replace` — после `delete()` файла нет на диске; после замены `file` и `save()` старого файла нет, новый есть.
  - `test_upload_path` — `doc.file.name` начинается с `f"category_docs/{category.pk}/"`.
- [ ] **Step 2:** `manage.py test catalog.tests_category_documents` — FAIL (нет модели).
- [ ] **Step 3:** модель + валидатор размера (`validate_category_document_size(file)`), `FileExtensionValidator(["pdf","doc","docx"])`,
  удаление файлов — сигналы `post_delete` и `pre_save` (сравнить со старым `file`) в `catalog/models.py` рядом с моделью.
  `verbose_name` «Файл инструкции» / «Файлы инструкций»; у полей — «Файл», «Название», «Порядок».
  Миграция `makemigrations catalog`.
- [ ] **Step 4:** в `CategoryAdmin` — `inlines = [CategoryDocumentInline]` (`TabularInline`, `extra = 1`, поля `file`, `name`, `order`).
- [ ] **Step 5:** тесты PASS; `manage.py check` без ошибок.
- [ ] **Step 6:** коммит «Каталог: файлы инструкций у раздела в админке».

### Task 2: Выбор файлов и поле `documents` в карточке товара

**Files:**
- Create: `backend/storefront/documents.py`
- Modify: `backend/storefront/views_products.py` (`_detail_response`)
- Modify: `backend/storefront/serializers.py` (рядом с `ProductVideoSerializer`, поле в `ProductDetailSerializer`; `LinkDetailSerializer` наследует или получает то же поле)
- Modify: `frontend/openapi/storefront.yaml`, `frontend/app/types/api.d.ts` (генерация)
- Test: `backend/storefront/tests/test_documents.py`

**Interfaces:**
- Consumes: `CategoryDocument`, `category.documents` (Task 1).
- Produces: `category_documents(categories: list[Category]) -> list[dict]`, элемент `{"name": str, "url": str, "ext": str, "size": int | None}`;
  `ext` — нижний регистр без точки; схема `ProductDocument` в OpenAPI; поле `documents: ProductDocument[]` у `ProductDetail` и `LinkDetail`.

- [ ] **Step 1: Тесты** (`MediaMixin`, `APIClient`, фабрики `category`, `product`, `link`):
  - `test_product_gets_documents_of_nearest_category_with_files` — у корня 1 файл, у листа нет → в карточке файл корня.
  - `test_own_files_win_over_parent` — у корня и листа по файлу → только файл листа, порядок по `order`.
  - `test_missing_file_skipped` — запись есть, файл удалён с диска через `storage.delete` → `documents == []`, ответ 200.
  - `test_product_without_category` — `documents == []`.
  - `test_link_detail_has_documents` — карточка под машину (`link`) отдаёт те же файлы.
  - `test_cyrillic_name` — файл `Инструкция фары.pdf` → `name == "Инструкция фары"`, `ext == "pdf"`, `size == len(содержимого)`, `url` начинается с `/media/category_docs/` и не содержит пробела.
- [ ] **Step 2:** `manage.py test storefront.tests.test_documents` — FAIL.
- [ ] **Step 3:** `category_documents` — `reversed(categories)`, первая категория, у которой есть хоть одна запись с существующим файлом (`storage.exists`); размер — `file.size`, при `OSError` — `None`.
  Вызвать в `_detail_response` с `ancestors`, положить в `data["documents"]`. Без лишних запросов: `prefetch_related("documents")` для предков не нужен — один запрос на категорию допустим (предков ≤ 3).
- [ ] **Step 4:** тесты PASS; весь `manage.py test storefront` PASS.
- [ ] **Step 5:** `pnpm schema && pnpm types`; в `api.d.ts` есть `ProductDocument` и `documents`.
- [ ] **Step 6:** коммит «Витрина: файлы инструкций раздела в карточке товара (API)».

### Task 3: Проверка и формат файлов на фронте

**Files:**
- Modify: `frontend/app/utils/productDetail.ts`
- Test: `frontend/tests/productDetail.test.ts`

**Interfaces:**
- Consumes: `components['schemas']['ProductDocument']` (Task 2).
- Produces: `safeDocuments(documents: ProductDocument[]): ProductDocument[]`; `formatFileSize(bytes: number | null): string`;
  `documentIcon(ext: string): string`.

- [ ] **Step 1: Тесты:**
  - `safeDocuments` оставляет только `url`, начинающиеся с `/media/` и без `..`; `https://evil/x.pdf` и `/media/../x` отбрасываются.
  - `formatFileSize(1_258_291) === '1,2 МБ'`, `formatFileSize(400_000) === '391 КБ'`, `formatFileSize(null) === ''`.
  - `documentIcon('pdf') === 'mdi-file-pdf-box'`, `documentIcon('docx') === 'mdi-file-word-box'`, иначе `'mdi-file-document-outline'`.
- [ ] **Step 2:** `pnpm test` — FAIL.
- [ ] **Step 3:** реализация в `productDetail.ts` (КБ/МБ по 1024, одна цифра после запятой для МБ, запятая как разделитель).
- [ ] **Step 4:** `pnpm test` PASS.
- [ ] **Step 5:** коммит «Витрина: проверка и формат файлов инструкций».

### Task 4: Вкладки в просмотре и миниатюра «Файлы»

**Files:**
- Modify: `frontend/app/components/ImageLightbox.vue`
- Modify: `frontend/app/components/ProductGallery.vue`
- Modify: `frontend/app/components/ProductDetail.vue` (передать `documents`)

**Interfaces:**
- Consumes: `safeDocuments`, `formatFileSize`, `documentIcon` (Task 3); `ProductVideo` (есть).
- Produces: `ImageLightbox` props `images`, `videos?: ProductVideo[]`, `documents?: ProductDocument[]`;
  `v-model:tab` типа `'images' | 'videos' | 'files'`; `ProductGallery` prop `documents?: ProductDocument[]`.

- [ ] **Step 1:** `ImageLightbox` — строка вкладок над сценой: «Фото N» (если есть фото), «Видео N», «Файлы для скачивания N» (только если не пусто).
  Вкладка фото — как сейчас; видео — `ProductVideo` по одному с переключением миниатюрами; файлы — список: иконка, название, размер, ссылка `target="_blank" rel="noopener"`.
  Стрелки и свайп работают только на фото. Если открыт с `tab`, которой нет, — первая доступная.
- [ ] **Step 2:** `ProductGallery` — после видео миниатюра «Файлы» (иконка `mdi-file-document-outline`), если `documents` не пуст; клик открывает просмотр на `files`.
  Клик по фото — просмотр на `images` с тем же индексом (как сейчас). Просмотр рендерится, если есть фото, видео или файлы.
- [ ] **Step 3:** `ProductDetail.vue` передаёт `safeDocuments(detail.documents)`.
- [ ] **Step 4:** `pnpm typecheck` и `pnpm test` без ошибок.
- [ ] **Step 5: Проверка в браузере** (dev-серверы Django и Nuxt, файл загружен в админке к разделу «Лекала для фар/фонарей автомобиля»):
  карточка товара этого раздела — миниатюра «Файлы» видна; клик открывает вкладку файлов, файл скачивается; вкладки «Фото» и «Видео» переключаются;
  товар раздела без файлов — миниатюры и вкладки нет; телефон 390 px — вкладки переносятся и не вылезают за экран. Скриншоты в scratchpad.
- [ ] **Step 6:** коммит «Витрина: вкладки фото/видео/файлы в просмотре галереи, миниатюра «Файлы»».
