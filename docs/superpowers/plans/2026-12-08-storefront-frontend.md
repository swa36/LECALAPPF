# Фронтенд витрины на Nuxt (шаг 3 нового сайта) — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Новый сайт lekalappf.ru: страницы без покупки поверх API витрины `/api/v1/`, с SSR и SEO. Это главная, подбор марка → модель → поколение, каталог категорий, списки товаров, карточка товара и карточка под машину, поиск, инфостраницы, sitemap.xml и robots.txt. Фирменный стиль Lekala, шапка и подвал как у VDF, светлая, тёмная и системная тема.

**Architecture:** Приложение Nuxt 4 + Vuetify 3 в папке `frontend/` репозитория LekalaPPFShop.
- **Стек.** Тот же, что у `D:\Work\Python\newVdf\frontend`, чтобы на шаге 4 корзина, вход и оформление переносились из newVdf файлами.
- **Что берётся из newVdf.** Файлами копируются только нужные части: шапка, подвал, иконка шапки, галерея, страница ошибки и общий layout. Из них вырезается всё VDF-специфичное: антибот, капча, корзина, вход, избранное, праздники, рамки, сканер штрихкода. Страницы пишутся заново по утверждённым шаблонам.
- **Логика.** Всё, что можно проверить без браузера (тема, SEO, JSON-LD, разбор адресов и ошибок, sitemap), лежит в чистых функциях в `app/utils/` и `server/utils/` и проверяется `node --test`, как в newVdf.
- **Страницы.** Только собирают данные из API и раскладывают их по компонентам.

**Tech Stack:** Nuxt ^4.6.3, Vue ^3.5, Vuetify ^3.13.7 + vite-plugin-vuetify, @mdi/font, pnpm 10, Node 22, `node --test` (встроенный раннер, TypeScript без сборки), openapi-typescript (типы API из схемы OpenAPI шага 2).

**Spec:** `docs/superpowers/specs/2026-12-08-lekalappf-site-design.md` (разделы 2, 4 подход A, 5, 6 п. 3, 8 «Витрина и адреса» и «Оформление»).

**Визуальный образец:** `docs/superpowers/specs/assets/2026-12-08-storefront-mockups.html` — утверждённые владельцем шаблоны: главная, марка, модель, каталог под машину, карточка, категория. Открывается в браузере, тема переключается в шапке. Элементы покупки из шаблона (корзина, количество, «В корзину», «Войти», избранное, оптовая цена) относятся к шагу 4 и здесь не делаются. Логотип: `docs/superpowers/specs/assets/lekala-logo.png`.

## Global Constraints

- **Ветка и проверки.**
  - Ветка `feature/vehicles-from-1c` (вся работа над новым сайтом идёт в ней), коммиты на русском.
  - Фронтенд: `cd frontend && pnpm test` (`node --test tests/*.test.ts`) и `pnpm build` — оба зелёные после каждой задачи.
  - Бэкенд не меняется. Исключение — экспорт схемы в задаче 1. Его тесты (`.venv/Scripts/python.exe manage.py test --keepdb`, 264) остаются зелёными.
- **Зависимости.** Пакетный менеджер — pnpm. Новые зависимости: только `nuxt`, `vue`, `vue-router`, `vuetify`, `vite-plugin-vuetify`, `@mdi/font` (те же диапазоны, что в `newVdf/frontend/package.json`) и `openapi-typescript` в devDependencies. Pinia, Swiper, Яндекс-карты и прочее — не в этом шаге.
- **Данные.** Только из `/api/v1/` шага 2, контракт — схема OpenAPI.
  - При SSR запросы идут на `runtimeConfig.apiInternalUrl` (по умолчанию `http://127.0.0.1:8000`, env `NUXT_API_INTERNAL_URL`), в браузере — на свой origin (`/api/v1/...`).
  - В dev `nitro.devProxy` перенаправляет `/api` и `/media` на `http://127.0.0.1:8000`.
- **Фото.** Адреса фото из API относительные (`/media/...`) и выводятся как есть. В JSON-LD и `og:image` они превращаются в абсолютные через `runtimeConfig.public.siteUrl` (env `NUXT_PUBLIC_SITE_URL`, например `https://lekalappf.ru`).
- **Адреса страниц** совпадают с полями `path` из API:
  - `/`, `/info/<slug>/`, `/search/?q=`;
  - `/cars/`, `/cars/<make>/`, `/cars/<make>/<model>/`, `/cars/<make>/<model>/<generation>/`, `/cars/<make>/<model>/<generation>/<product>/`;
  - `/product/<slug>/`;
  - `/catalog/`, `/catalog/<slug_path>/`.

  Ссылки строятся только из `path` ответа API, никогда не собираются во фронтенде.
- **Фирменный стиль.**
  - Цвета светлой темы: `primary #365edc`, `primary-darken #2747b3`, фон `#f4f6fb`, поверхность `#ffffff`, текст `#1d2433`, вторичный текст `#6b7385`, линии `#e3e7ef`.
  - Цвета тёмной темы: `primary #5b7ff0`, фон `#10141c`, поверхность `#181e29`, текст `#e7ebf3`, вторичный `#98a2b6`, линии `#2a3242`. Значения взяты из шаблона.
  - Шрифт Montserrat (Google Fonts, `wght@400..800`), ширина контента 1200 px.
- **Тема.**
  - Выбор — «Светлая», «Тёмная», «Как в системе» (по умолчанию «Как в системе»).
  - Хранится в cookie `lekala_theme` (`light|dark|system`, 1 год, `SameSite=Lax`). Решённая тема — в cookie `lekala_theme_resolved` (`light|dark`).
  - SSR отдаёт HTML уже в нужной теме, без вспышки светлой.
- **Контакты в одном файле** `app/utils/site.ts`. Владелец подтверждает их перед запуском, поэтому их не дублируют по компонентам:
  - телефон `+7 (900) 572-92-29` (`tel:+79005729229`);
  - адрес `248008, Калуга, ул. Механизаторов, 40`;
  - почта `infolppf@mail.ru` (так стоит в mailto текущего сайта);
  - часы `Пн–Пт 9:00–18:00`;
  - VK `https://vk.com/lekalappf`, Telegram `https://t.me/79005729229`, YouTube `https://www.youtube.com/channel/UC2ks40VM6z4O-MPXSyfRCiQ`, WhatsApp `https://wa.me/79005729229`.
- **Название в заголовках.** `titleTemplate: '%s | LEKALA PPF'`, `htmlAttrs.lang = 'ru'`.
- **Наличие.** Остаток и «нет в наличии» не показываются. Вместо них — `production_time` из ответа карточки с пометкой «Под заказ».
- **Статусы ответа SSR:**
  - несуществующая страница → 404;
  - снятый товар (410 от API) → 410;
  - удалённая связка (404 с `product_path`) → 301 на `product_path`;
  - API недоступен → 503.

  Ни в одном из этих случаев нет 200 с текстом ошибки и нет 500.

## Review Focus

1. **Удалённая связка.** 1С удалила связку товара с машиной, а адрес `/cars/…/<product>/` уже в поиске. Ожидается 301 на общую страницу товара, а не страница 404. Тесты: `toPageError: 404 с product_path → редирект 301` (задача 4) и проверка в `ssr-smoke` (задача 9).
2. **Тема без вспышки.** Покупатель выбрал «Тёмная» или «Как в системе» при тёмной системе и обновил страницу: первый же HTML приходит в тёмной теме. Тесты: `resolveTheme` (задача 2) и проверка в `ssr-smoke` с cookie `lekala_theme=dark` (задача 9).
3. **Снятый товар.** Карточка снятого с продажи товара отдаёт статус 410 с нормальной страницей ошибки, а не 200 и не 500. Тесты: `toPageError: 410` (задача 4) и `ssr-smoke` (задача 9).
4. **Товар без цены.** Карточка показывает «Цена по запросу». JSON-LD при этом без `offers`, иначе Яндекс и Google пишут ошибку разметки. Тесты: `formatPrice(null)` (задача 1) и `productJsonLd без цены` (задача 4).
5. **Фильтры и страница в адресе.** `?zone=…&ordering=price&page=2` переживает перезагрузку и копирование ссылки. Мусор в адресе (`?page=abc`, `?ordering=drop`) не ломает страницу, а сводится к значениям по умолчанию. Тест: `listQueryFromRoute` (задача 6).

---

## Файлы

`frontend/` (новое):
- **Конфигурация:** `package.json`, `pnpm-lock.yaml`, `nuxt.config.ts`, `tsconfig.json`, `.gitignore` (`node_modules`, `.nuxt`, `.output`, `.data`).
- **Схема API:** `openapi/storefront.yaml` (схема шага 2), `app/types/api.d.ts` (сгенерированные типы).
- **Корень приложения:** `app/app.vue`, `app/error.vue`, `app/layouts/default.vue`.
- **Плагины:** `app/plugins/vuetify.ts`, `app/plugins/theme.ts`.
- **Composables:** `app/composables/useStorefrontApi.ts`, `useApiPage.ts`, `useTheme.ts`.
- **Утилиты** (`app/utils/`): `site.ts`, `format.ts`, `theme.ts`, `seo.ts`, `jsonld.ts`, `apiError.ts`, `listQuery.ts`.
- **Компоненты** (`app/components/`): `LogoLekala.vue`, `ThemeSwitch.vue`, `AppHeader.vue`, `AppFooter.vue`, `HeaderIconLink.vue`, `CatalogMenu.vue`, `SearchBox.vue`, `Breadcrumbs.vue`, `BannerCarousel.vue`, `MakeTiles.vue`, `TileGrid.vue`, `ProductCard.vue`, `ProductList.vue`, `ZoneChips.vue`, `SortSelect.vue`, `ProductGallery.vue`, `ProductDetail.vue`.
- **Страницы** (`app/pages/`):
  - `index.vue`, `search.vue`, `info/[slug].vue`;
  - `cars/index.vue`, `cars/[make]/index.vue`, `cars/[make]/[model]/index.vue`, `cars/[make]/[model]/[generation]/index.vue`, `cars/[make]/[model]/[generation]/[product].vue`;
  - `product/[slug].vue`;
  - `catalog/index.vue`, `catalog/[...path].vue`.
- **Сервер:** `server/routes/sitemap.xml.ts`, `server/routes/robots.txt.ts`, `server/utils/sitemap.ts`.
- **Тесты** (`tests/`): `format.test.ts`, `theme.test.ts`, `seo.test.ts`, `jsonld.test.ts`, `apiError.test.ts`, `listQuery.test.ts`, `sitemap.test.ts`, `ssr-smoke.mjs` (запускается вручную при поднятом бэкенде).
- **Ассеты:** `public/brand/logo.png` (копия `docs/superpowers/specs/assets/lekala-logo.png`), `public/favicon.ico` (из логотипа, квадрат с «PPF»).

Корень репозитория: `.gitignore` дополняется `frontend/node_modules/`, `frontend/.nuxt/`, `frontend/.output/`.

---

### Task 1: Каркас Nuxt, тема Vuetify в цветах Lekala, клиент API

**Files:**
- Create: `frontend/{package.json, nuxt.config.ts, tsconfig.json, .gitignore}`, `app/app.vue`, `app/layouts/default.vue` (пока `<v-app><v-main><slot/></v-main></v-app>`), `app/plugins/vuetify.ts`, `app/composables/useStorefrontApi.ts`, `app/utils/format.ts`, `app/utils/site.ts`, `app/pages/index.vue` (заглушка «LEKALA PPF»), `openapi/storefront.yaml`, `app/types/api.d.ts`, `tests/format.test.ts`.
- Modify: корневой `.gitignore`.

**Interfaces:**
- Produces:
  - Скрипты `package.json`:
    - `dev`, `build`, `preview`, `postinstall: nuxt prepare`;
    - `test: node --test tests/*.test.ts`;
    - `schema` = `cd .. && .venv/Scripts/python.exe manage.py spectacular --file frontend/openapi/storefront.yaml`;
    - `types: openapi-typescript openapi/storefront.yaml -o app/types/api.d.ts`.
  - `nuxt.config.ts`:
    - `app.head`: `lang="ru"`, `titleTemplate: '%s | LEKALA PPF'`, preconnect и stylesheet Montserrat;
    - `css: ['vuetify/styles', '@mdi/font/css/materialdesignicons.css']`;
    - `build.transpile: ['vuetify']`;
    - `runtimeConfig: { apiInternalUrl: 'http://127.0.0.1:8000', public: { siteUrl: '' } }`;
    - `nitro.devProxy` для `/api` и `/media` на `http://127.0.0.1:8000`;
    - `experimental.entryImportMap: false` — причина в комментарии к `nuxt.config.ts` newVdf: старые iPhone.
  - `app/plugins/vuetify.ts`: `createVuetify` с темами `light` и `dark` из Global Constraints, `defaults.global.style.fontFamily = "'Montserrat', sans-serif"`, иконки mdi. Начальную тему выбирает задача 2, здесь — `light`.
  - `useStorefrontApi(): { get<T>(path: string, query?: Record<string, string | number | undefined>): Promise<T> }`.
    - `path` — путь API без хоста (`/api/v1/cars/`). Пустые значения `query` отбрасываются.
    - База: `import.meta.server ? apiInternalUrl : ''`.
  - `formatPrice(value: number | null): string` — `2490` → `"2 490 ₽"` (неразрывные пробелы `\u00a0` между разрядами и перед ₽); `null` → `"Цена по запросу"`.
  - `site.ts`: `export const SITE = { name: 'LEKALA PPF', phone, phoneHref, email, address, hours, socials: [{ key: 'vk' | 'tg' | 'yt' | 'wa', label, href, icon }] }` — значения из Global Constraints.
  - Типы API: `import type { components } from '~/types/api'`, дальше `components['schemas']['ProductDetail']` и т. п.

- [ ] **Step 1: Создать проект.**
  - Файлы выше. Зависимости: `pnpm add nuxt@^4.6.3 vue@^3.5.44 vue-router@^4.6.4 @mdi/font@^7.4.47` и `pnpm add -D vuetify@^3.13.7 vite-plugin-vuetify@^2.1.3 openapi-typescript`. В `package.json` указать `"packageManager": "pnpm@10.33.2"`.
  - Затем `pnpm schema` и `pnpm types`. Сгенерированные `openapi/storefront.yaml` и `app/types/api.d.ts` коммитятся.
- [ ] **Step 2: Тест.** `tests/format.test.ts`:
  - `formatPrice(2490) === "2\u00a0490\u00a0₽"`;
  - `formatPrice(1400) === "1\u00a0400\u00a0₽"`;
  - `formatPrice(990) === "990\u00a0₽"`;
  - `formatPrice(null) === "Цена по запросу"`;
  - дробная `1499.5` → `"1\u00a0500\u00a0₽"` (округление до рубля).
- [ ] **Step 3:** Запустить `pnpm test`. Ожидается: FAIL (нет `format.ts`).
- [ ] **Step 4:** Реализовать `format.ts`, `site.ts`, клиент API, плагин Vuetify.
- [ ] **Step 5:** Запустить `pnpm test` и `pnpm build`. Ожидается: тесты OK, сборка без ошибок.
- [ ] **Step 6: Коммит.** `Фронтенд: каркас Nuxt 4 + Vuetify в цветах Lekala, клиент API витрины`

### Task 2: Тема без вспышки и логотип

**Files:** Create `app/utils/theme.ts`, `app/plugins/theme.ts`, `app/composables/useTheme.ts`, `app/components/ThemeSwitch.vue`, `app/components/LogoLekala.vue`, `public/brand/logo.png`, `public/favicon.ico`, `tests/theme.test.ts`

**Interfaces:**
- Produces (`app/utils/theme.ts`):
  - `type ThemePref = 'light' | 'dark' | 'system'`, `type ThemeName = 'light' | 'dark'`.
  - `THEME_COOKIE = 'lekala_theme'`, `THEME_RESOLVED_COOKIE = 'lekala_theme_resolved'`.
  - `parseThemePref(value: unknown): ThemePref` — всё, кроме `light`/`dark`/`system`, даёт `system`.
  - `resolveTheme(pref: ThemePref, opts: { resolvedCookie?: string, hint?: string | null }): ThemeName`:
    - `light` и `dark` — как есть;
    - `system`: значение `resolvedCookie`, если оно `light` или `dark`, иначе заголовок `Sec-CH-Prefers-Color-Scheme` (`hint === 'dark'` → `dark`), иначе `light`.
- Produces (плагин и composable):
  - `app/plugins/theme.ts` выполняется после `vuetify`.
    - На SSR читает обе cookie и заголовок `sec-ch-prefers-color-scheme`, ставит `vuetify.theme.global.name` и заголовки ответа `Accept-CH: Sec-CH-Prefers-Color-Scheme`, `Vary: Sec-CH-Prefers-Color-Scheme`, `Critical-CH: Sec-CH-Prefers-Color-Scheme`.
    - В браузере при `system` слушает `matchMedia('(prefers-color-scheme: dark)')` и обновляет тему и `lekala_theme_resolved`.
  - `useTheme(): { pref: Ref<ThemePref>, theme: ComputedRef<ThemeName>, setPref(p: ThemePref): void }` — пишет обе cookie через `useCookie` (`maxAge` 1 год, `sameSite: 'lax'`).
- Produces (компоненты):
  - `ThemeSwitch.vue` — три кнопки «Светлая», «Тёмная», «Авто» с иконками `mdi-white-balance-sunny`, `mdi-weather-night`, `mdi-theme-light-dark`, `aria-pressed` на выбранной. Вид — переключатель-«пилюля» из шаблона.
  - `LogoLekala.vue` — inline SVG по `lekala-logo.png`:
    - «LEKALA» жирным цветом `currentColor`;
    - «PPF» цветом `rgb(var(--v-theme-primary))` в рамке из синих уголков-штрихов;
    - подпись «ЛЕКАЛА ПЛЕНКИ ДЛЯ АВТО» цветом вторичного текста;
    - `role="img"`, `aria-label="LEKALA PPF"`, проп `height` (по умолчанию 40);
    - в тёмной теме читается на тёмном фоне без подложки.

- [ ] **Step 1: Тест.** `tests/theme.test.ts`:
  - `parseThemePref('dark') === 'dark'`, `parseThemePref('evil') === 'system'`, `parseThemePref(undefined) === 'system'`;
  - `resolveTheme('dark', {}) === 'dark'`, `resolveTheme('light', { hint: 'dark' }) === 'light'`;
  - `resolveTheme('system', { resolvedCookie: 'dark' }) === 'dark'`;
  - `resolveTheme('system', { resolvedCookie: 'x', hint: 'dark' }) === 'dark'`;
  - `resolveTheme('system', {}) === 'light'`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация. Временно вывести `LogoLekala` и `ThemeSwitch` на заглушке главной.
- [ ] **Step 4:** Запустить `pnpm test` и `pnpm build`. Ожидается: OK. Затем `pnpm preview` и `curl -s -H "Cookie: lekala_theme=dark" http://localhost:3000/`: в HTML есть `v-theme--dark`, без cookie — `v-theme--light`.
- [ ] **Step 5: Коммит.** `Фронтенд: светлая, тёмная и системная тема без вспышки, логотип Lekala в SVG`

### Task 3: Шапка, подвал, меню каталога, строка поиска

**Files:**
- Create `AppHeader.vue` (из `newVdf/frontend/app/components/Header.vue`), `AppFooter.vue` (из `Footer.vue`), `HeaderIconLink.vue` (копия), `CatalogMenu.vue`, `SearchBox.vue`.
- Modify `app/layouts/default.vue`.

**Interfaces:**
- Consumes: `SITE`, `ThemeSwitch`, `LogoLekala`, `useStorefrontApi`; API `GET /api/v1/pages/` (меню), `GET /api/v1/categories/` (дерево), `GET /api/v1/search/?q=&page_size=5`.
- Produces (`AppHeader.vue`) — копия разметки и стилей Header.vue newVdf (верхняя полоса + основная полоса + мобильная шапка, скрытие при прокрутке, `--app-header-height` и inline-скрипт против прыжка из `layouts/default.vue` newVdf). Удаляется: вход, аккаунт, корзина, избранное, плавающая корзина, акции, сканер штрихкода, капча, `useAuthStore`/`useCartStore`. Наполнение по шаблону:
  - верхняя полоса — пункты меню из `/api/v1/pages/` (`title` → `path`), телефон `SITE.phone`, `ThemeSwitch`;
  - основная полоса — синий блок бренда (`LogoLekala` на белой плашке + кнопка «Каталог» с бургером, открывает `CatalogMenu`), `SearchBox`, ссылка «Подбор по авто» → `/cars/`.
- Produces (`CatalogMenu.vue`) — `v-navigation-drawer` (`temporary`). Вверху «Подбор по авто» → `/cars/`, ниже корни дерева категорий раскрываемым списком до второго уровня, у каждого `count`. Пропсы `modelValue: boolean`, событие `update:modelValue`. Дерево грузится при первом открытии.
- Produces (`SearchBox.vue`) — `v-autocomplete` без фильтрации на клиенте, задержка 300 мс, минимум 2 символа.
  - Варианты: сначала `vehicles` (подзаголовок «Марка» или «Модель»), затем до 5 `results` (подзаголовок — цена через `formatPrice`).
  - Выбор → `navigateTo(item.path)`. Enter или иконка лупы → `/search/?q=<текст>`.
- Produces (`AppFooter.vue`) — копия разметки и стилей Footer.vue newVdf с наполнением из шаблона:
  - логотип и слоган «Интернет-магазин готовых лекал PPF для авто и мото»;
  - колонка «Каталог» — корни категорий и «Подбор по авто»;
  - колонка «Покупателям» — меню из `/api/v1/pages/`;
  - контакты и соцсети из `SITE`;
  - `© <текущий год> LekalaPPF`.

  Удаляются гирлянда, праздники и ссылки VDF. Цвета — из темы Vuetify, а не константами: подвал читается в обеих темах.
- Produces (`layouts/default.vue`) — `<v-app>` + `AppHeader` + `<v-main>` со `<slot/>` в контейнере 1200 px + `AppFooter`. Данные меню и дерева грузятся `useAsyncData` с ключами `pages-menu` и `categories-tree`, чтобы шапка и подвал брали их без второго запроса.

- [ ] **Step 1:** Скопировать файлы из newVdf и вычистить VDF-специфику. Проверка вычистки: `grep -rEi "vdf|captcha|antibot|holiday|frame|cart|auth|favorite|barcode" frontend/app` не находит ничего, кроме слов в комментариях, объясняющих отличия.
- [ ] **Step 2:** Запустить `pnpm build`. Ожидается: OK.
- [ ] **Step 3: Ручная проверка.** `pnpm dev` при поднятом Django (`runserver 127.0.0.1:8000`). На ширинах 1280 и 390 px: шапка, меню каталога, подсказки поиска («aito m5»), подвал в обеих темах. Найденное исправить.
- [ ] **Step 4: Коммит.** `Фронтенд: шапка и подвал по образцу VDF, меню каталога, поиск с подсказками`

### Task 4: SEO, JSON-LD, ошибки и загрузка страниц

**Files:** Create `app/utils/seo.ts`, `app/utils/jsonld.ts`, `app/utils/apiError.ts`, `app/composables/useApiPage.ts`, `app/error.vue` (по образцу newVdf), `app/components/Breadcrumbs.vue`, `tests/seo.test.ts`, `tests/jsonld.test.ts`, `tests/apiError.test.ts`

**Interfaces:**
- Produces (`seo.ts`): `pageSeo(seo: { title: string, description: string, canonical: string, noindex?: boolean }, siteUrl: string): { title, description, canonical, robots, ogUrl }`.
  - `canonical = siteUrl` без конечного `/` + `seo.canonical`;
  - `robots` = `noindex, follow` при `noindex`, иначе `index, follow`;
  - `ogUrl = canonical`.
- Produces (`jsonld.ts`):
  - `productJsonLd(detail: ProductDetail | LinkDetail, siteUrl: string): object` — `@type: Product`, `name`, `sku = article`, `image` (абсолютные), `description`, `url`.
    - `offers` (`@type: Offer`, `price`, `priceCurrency: 'RUB'`, `availability: 'https://schema.org/InStock'` — товар всегда под заказ, `url`) — только если `price !== null`.
  - `breadcrumbJsonLd(crumbs: { name: string, path: string | null }[], siteUrl: string): object` — `BreadcrumbList`. Первый элемент «Главная» → `/`, крошки без `path` пропускаются.
- Produces (`apiError.ts`): `toPageError(err: unknown): { statusCode: number, redirect?: string, message: string }`:
  - `FetchError` 404 с `data.product_path` → `{ statusCode: 301, redirect: product_path }`;
  - 404 → 404 «Страница не найдена»;
  - 410 → 410 «Товар снят с продажи»;
  - 400 → 404 (кривой адрес — это несуществующая страница);
  - нет ответа или 5xx → 503 «Сайт временно недоступен».
- Produces (`useApiPage`): `useApiPage<T>(key: string, path: string | (() => string), query?: () => Record<string, …>): Promise<Ref<T>>`.
  - Обёртка `useAsyncData` + `useStorefrontApi().get`. При ошибке: если есть `redirect` — `navigateTo(redirect, { redirectCode: 301, external: false })`, иначе `throw createError({ statusCode, statusMessage: message, fatal: true })`. При `fatal: true` SSR отдаёт `error.vue` с нужным статусом.
  - `useApiPage` также ставит `useSeoMeta`/`useHead` из `data.seo` через `pageSeo`, если у ответа есть `seo`.
- Produces (`Breadcrumbs.vue`): проп `items: { name: string, path: string | null }[]`, первым всегда «Главная». Последний элемент — текст, не ссылка.
- Produces (`error.vue`): заголовок и текст по коду (404, 410, 503, прочее), кнопки «На главную» и «Подбор по авто», `useHead({ meta: [{ name: 'robots', content: 'noindex' }] })`.

- [ ] **Step 1: Тесты.**
  - `seo.test.ts`: canonical без двойного слэша при `siteUrl` с `/` на конце и без него; `noindex: true` → `noindex, follow`.
  - `jsonld.test.ts`:
    - карточка с ценой 2490 → `offers.price === 2490` и `availability` InStock;
    - **`productJsonLd без цены`** — `price: null` → нет ключа `offers` (Review Focus 4);
    - фото `/media/a.webp` → `https://lekalappf.ru/media/a.webp`;
    - крошки: «Главная» первой, элемент с `path: null` пропущен.
  - `apiError.test.ts`:
    - **404 с `product_path` → редирект 301** (Review Focus 1);
    - **410 → 410** (Review Focus 3);
    - 400 → 404;
    - `new Error('ECONNREFUSED')` без ответа → 503.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить `pnpm test` и `pnpm build`. Ожидается: OK.
- [ ] **Step 5: Коммит.** `Фронтенд: SEO, JSON-LD, страница ошибок и единая загрузка данных страниц`

### Task 5: Главная, все марки, инфостраницы

**Files:** Create `app/pages/index.vue`, `cars/index.vue`, `info/[slug].vue`, `components/BannerCarousel.vue`, `MakeTiles.vue`

**Interfaces:**
- Consumes: `useApiPage`, `Breadcrumbs`, `GET /api/v1/home/`, `/api/v1/cars/`, `/api/v1/categories/` (из `useAsyncData('categories-tree')`), `/api/v1/pages/<slug>/`.
- Produces (`index.vue`) — разделы по шаблону «1. Главная»:
  - `BannerCarousel` из `banners` (`v-carousel`; `image` фоном, `title`, `subtitle`, кнопка «Подобрать по авто» или `link`; без баннеров — блок с градиентом шаблона и заголовком «Бронирование авто плёнкой — это просто!»);
  - «Подбор по автомобилю» — `MakeTiles` из `makes` (первые 20 и кнопка «Показать все N марок» → `/cars/`);
  - «Каталог» — плитки корней категорий (`name`, `count`, `path`);
  - преимущества — 4 статичных пункта из шаблона: «Точный крой», «Доставка по России», «Оплата онлайн или счёт», «Опт для студий»;
  - «О магазине» — HTML из `/api/v1/pages/home/` (`v-html`), при 404 раздел скрыт.
  - SEO главной: `title = 'Готовые лекала PPF для авто и мото'`, `description` — первый абзац «О магазине» или подпись баннера по умолчанию.
- Produces (`MakeTiles.vue`): пропы `makes: MakeList[]`, `limit?: number`. Плитка — логотип (`logo`) или название, ссылка на `path`, в `title` — число товаров.
- Produces (`cars/index.vue`): h1 «Подбор лекал по марке автомобиля», `MakeTiles` без ограничения, поле фильтра марок на клиенте.
- Produces (`info/[slug].vue`): h1 `title`, `v-html` `content`, SEO из `seo`.

- [ ] **Step 1:** Реализация.
- [ ] **Step 2:** Запустить `pnpm build`. Затем `pnpm dev` при поднятом Django: главная, `/cars/`, `/info/<slug>/` и несуществующая `/info/nope/` (ожидается 404 через `error.vue`). Обе темы, 1280 и 390 px.
- [ ] **Step 3: Коммит.** `Фронтенд: главная, все марки и инфостраницы`

### Task 6: Подбор марка → модель → поколение и списки товаров

**Files:**
- Create `app/utils/listQuery.ts`, `tests/listQuery.test.ts`, `components/TileGrid.vue`, `ProductCard.vue`, `ProductList.vue`, `ZoneChips.vue`, `SortSelect.vue`.
- Create `pages/cars/[make]/index.vue`, `pages/cars/[make]/[model]/index.vue`, `pages/cars/[make]/[model]/[generation]/index.vue`.

**Interfaces:**
- Produces (`listQuery.ts`):
  - `type ListQuery = { zone?: string, ordering: 'name' | 'price' | '-price', page: number }`;
  - `listQueryFromRoute(query: Record<string, unknown>): ListQuery` — `ordering` вне списка → `name`; `page` — целое ≥ 1, иначе 1; `zone` — непустая строка `[a-z0-9-]+`, иначе `undefined`; массивы (`?page=1&page=2`) — первый элемент;
  - `listApiParams(base: { category?: string, make?: string, model?: string, generation?: string }, q: ListQuery): Record<string, string>` — `page` и `ordering` пропускаются, если равны значениям по умолчанию;
  - `routeQueryFor(q: ListQuery): Record<string, string>` — то же для адреса страницы.
- Produces (`ProductList.vue`): пропы `base` (как в `listApiParams`), `title?: string`.
  - Сам читает `useRoute().query` через `listQueryFromRoute` и грузит `/api/v1/products/` через `useAsyncData` с ключом из `base` и запроса. Перезагрузка — по `watch` на `route.query`.
  - Показывает `ZoneChips` (из `facets.zones`, клик меняет `?zone`, сбрасывает `page`), `SortSelect` («По названию», «Дешевле», «Дороже»), сетку `ProductCard` и `v-pagination` (смена страницы — `router.push` с `routeQueryFor`, прокрутка к началу списка).
  - Пустой список — «Товаров пока нет» и ссылка «Подбор по авто».
- Produces (`ProductCard.vue`): проп `card: Card`. Фото (`image` или серый силуэт), `name` (3 строки с многоточием), артикул, `formatPrice(price)`, у связки — подпись `vehicle.title`. Вся карточка — ссылка на `path`.
- Produces (`TileGrid.vue`): пропы `items: { title: string, subtitle?: string, path: string, image: string | null }[]`. Фото или силуэт машины (иконка `mdi-car-side`).
- Produces (страницы, по шаблонам «2», «3», «4»):
  - `/cars/<make>/` — крошки, h1 «Лекала PPF для <Марка>», шаги подбора («1. Марка: X ✕» → `/cars/`), `TileGrid` моделей (подзаголовок — число товаров), затем `ProductList` с `base={ make }`;
  - `/cars/<make>/<model>/` — то же для поколений (подзаголовок — `years` и число товаров), `ProductList` с `{ make, model }`;
  - `/cars/<make>/<model>/<generation>/` — блок «Ваш автомобиль» (фото поколения, `title`, «Сменить авто» → `/cars/`), `ProductList` с `{ make, model, generation }`.
  - Slug для `base` берётся из параметров маршрута.

- [ ] **Step 1: Тест.** `tests/listQuery.test.ts` (Review Focus 5):
  - `listQueryFromRoute({})` → `{ ordering: 'name', page: 1 }`;
  - `{ page: 'abc', ordering: 'drop' }` → значения по умолчанию;
  - `{ page: '2', ordering: '-price', zone: 'fary' }` → как есть;
  - `{ zone: '<script>' }` → без `zone`;
  - `{ page: ['3', '4'] }` → `page: 3`;
  - `listApiParams({ make: 'aito' }, { ordering: 'name', page: 1 })` → `{ make: 'aito' }`;
  - `routeQueryFor({ ordering: 'price', page: 2, zone: 'fary' })` → `{ ordering: 'price', page: '2', zone: 'fary' }`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить `pnpm test` и `pnpm build`. Ожидается: OK. Затем `pnpm dev`: пройти AITO → M5 → поколение, фильтр зоны, сортировку, вторую страницу, обновление страницы с параметрами и `?page=abc`.
- [ ] **Step 5: Коммит.** `Фронтенд: подбор марка → модель → поколение и списки товаров с фильтрами`

### Task 7: Каталог категорий и поиск

**Files:** Create `pages/catalog/index.vue`, `pages/catalog/[...path].vue`, `pages/search.vue`

**Interfaces:**
- Consumes: `ProductList`, `TileGrid`, `Breadcrumbs`, `useApiPage`; API `/api/v1/categories/`, `/api/v1/categories/<slug_path>/`, `/api/v1/search/`.
- Produces:
  - `/catalog/` — h1 «Каталог», плитки корней дерева (`name`, `count`).
  - `/catalog/<slug_path>/` — шаблон «6. Категория»: крошки из `breadcrumbs`, h1 `name`, подкатегории чипами со счётчиком, `ProductList` с `base={ category: <slug_path без конечного слэша> }`. Параметр `path` маршрута — массив сегментов, их надо соединить через `/`.
  - `/search/?q=` — h1 «Результаты поиска: «q»», при `vehicles` — ряд чипов-ссылок «Марка/Модель», затем карточки `results` с пагинацией (`?page`).
    - Пустой запрос — подсказка «Введите марку, модель или артикул».
    - Ноль результатов — «Ничего не нашлось» и ссылка «Подбор по авто».
    - `robots: noindex, follow` всегда.

- [ ] **Step 1:** Реализация. Пагинация поиска — `listQueryFromRoute`/`routeQueryFor` из задачи 6, `zone` и `ordering` не используются.
- [ ] **Step 2:** Запустить `pnpm build`. Затем `pnpm dev`: `/catalog/`, вложенная категория, вторая страница, `/search/?q=пленка фары chery tiggo`, `/search/?q=`.
- [ ] **Step 3: Коммит.** `Фронтенд: каталог категорий и страница поиска`

### Task 8: Карточка товара и карточка под машину

**Files:** Create `components/ProductGallery.vue` (из `newVdf/frontend/app/components/ProductGallery.vue` + `ProductImageDialog*.vue`, адаптировать к `images: {url, alt}[]`), `components/ProductDetail.vue`, `pages/product/[slug].vue`, `pages/cars/[make]/[model]/[generation]/[product].vue`

**Interfaces:**
- Consumes: `useApiPage` (редирект 301 и 410 уже внутри), `productJsonLd`, `breadcrumbJsonLd`, `formatPrice`, `Breadcrumbs`; API `/api/v1/products/<slug>/`, `/api/v1/cars/<make>/<model>/<generation>/<product>/`.
- Produces (`ProductDetail.vue`, проп `detail: ProductDetail | LinkDetail`) — по шаблону «5. Карточка товара», без покупки:
  - крошки из `breadcrumbs`, h1 `name`, «Артикул `article`»;
  - `ProductGallery` (миниатюры, просмотр во весь экран);
  - справа — цена `formatPrice(price)` и строка «Под заказ · `production_time`» с зелёной точкой;
  - блок «Этот комплект подходит также к:» из `vehicles`, текущая машина (`vehicle`) помечена «вы здесь»;
  - вкладки «Описание» (`description` с переносами строк), «Характеристики» (`attributes`, зоны `zones`, «Автомобиль» = `vehicle.make.name` + `vehicle.model.name` + `vehicle.generation.title` для связки), «Видеоинструкция» — только при `video_url`, ссылка в новой вкладке.
  - JSON-LD `productJsonLd` и `breadcrumbJsonLd` через `useHead({ script: [{ type: 'application/ld+json', innerHTML: JSON.stringify(...) }] })`, `og:image` — первое фото абсолютным адресом.
- Produces (страницы): обе вызывают `useApiPage` со своим API-путём и рисуют `ProductDetail`. `seo.noindex` общей карточки товара со связками уходит в `robots` через `pageSeo`.

- [ ] **Step 1:** Реализация.
- [ ] **Step 2:** Запустить `pnpm test` и `pnpm build`. Затем `pnpm dev`:
  - карточка под машину (`name` — `site_name`, первые фото — машины);
  - общая карточка товара со связками (`robots` = noindex в HTML);
  - товар без связок;
  - несуществующий товар — 404;
  - адрес связки с чужим поколением — 301 на общую карточку.
- [ ] **Step 3: Коммит.** `Фронтенд: карточка товара и карточка под машину`

### Task 9: sitemap.xml, robots.txt, SSR-проверка

**Files:** Create `server/utils/sitemap.ts`, `server/routes/sitemap.xml.ts`, `server/routes/robots.txt.ts`, `tests/sitemap.test.ts`, `tests/ssr-smoke.mjs`

**Interfaces:**
- Produces (`server/utils/sitemap.ts`):
  - `buildSitemapXml(data: { categories: string[], cars: string[], products: string[], links: string[], pages: string[] }, siteUrl: string): string`:
    - `<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">`;
    - первой `/`, затем `/cars/`, `/catalog/` и все пути в порядке: категории, машины, связки, товары, страницы;
    - XML-экранирование `& < > " '`, без дублей.
  - `buildRobots(siteUrl: string): string`:
    ```
    User-agent: *
    Disallow: /search/
    Disallow: /api/
    Sitemap: <siteUrl>/sitemap.xml
    ```
- Produces (маршруты):
  - `GET /sitemap.xml` — данные `GET <apiInternalUrl>/api/v1/sitemap/`, `Content-Type: application/xml; charset=utf-8`, `Cache-Control: public, max-age=3600`. API недоступен → 503;
  - `GET /robots.txt` — `text/plain`.
- Produces (`tests/ssr-smoke.mjs`) — `node tests/ssr-smoke.mjs <baseUrl>` против собранного `node .output/server/index.mjs` и поднятого Django с данными. Проверяет и печатает таблицу:
  - `/` 200 с `<h1`;
  - `/cars/` 200;
  - первая марка, модель, поколение из `/api/v1/cars/…` — 200, в HTML есть `rel="canonical"`;
  - первая связка из `/api/v1/products/?make=…` — 200, в HTML `application/ld+json`;
  - адрес этой связки с подменённым поколением (`/cars/<make>/<model>/no-such-gen/<product>/`) — 301 на `/product/<slug>/` (`redirect: 'manual'`);
  - `/product/no-such-product/` — 404;
  - архивный товар, если адрес передан аргументом `--archived=/product/<slug>/`, — 410;
  - `Cookie: lekala_theme=dark` на `/` — в HTML `v-theme--dark`;
  - `/sitemap.xml` 200 с `<urlset`;
  - `/robots.txt` содержит `Sitemap:`.

  Код выхода не 0 при любой несовпавшей проверке.

- [ ] **Step 1: Тест.** `tests/sitemap.test.ts`:
  - экранирование `&` в пути;
  - отсутствие дублей;
  - `siteUrl` с `/` и без даёт одинаковые адреса;
  - robots содержит `Sitemap: https://lekalappf.ru/sitemap.xml`.
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить `pnpm test` и `pnpm build`. Ожидается: OK.
- [ ] **Step 5: SSR-проверка.**
  - Поднять Django на копии базы (`runserver 127.0.0.1:8000`), затем `NUXT_PUBLIC_SITE_URL=https://lekalappf.ru node .output/server/index.mjs` и `node tests/ssr-smoke.mjs http://localhost:3000 --archived=<адрес архивного товара из базы>`. Ожидается: все строки OK, код выхода 0.
  - Время ответа главной и карточки под машину записать в ledger.
  - Если исполнитель не может поднимать серверы (песочница), шаг выполняет контролёр.
- [ ] **Step 6: Коммит.** `Фронтенд: sitemap.xml, robots.txt и SSR-проверка страниц`

### Task 10: Окно «Каталог» как у JooToon

Решение владельца (2026-12-09): кнопка «Каталог» в шапке открывает не боковое меню категорий, а большое окно подбора по машине, как на jootoon.ru.

**Files:** Modify `app/components/CatalogMenu.vue` (переписать), `app/components/AppHeader.vue`, `app/layouts/default.vue`; Create `app/utils/catalogMenu.ts`, `tests/catalogMenu.test.ts`

**Interfaces:**
- Consumes: `GET /api/v1/cars/` (`MakeList[]`: `name`, `slug`, `path`, `logo`, `count`), `GET /api/v1/cars/<make>/` (`MakeDetail.models[]`: `name`, `path`, `image`, `count`), дерево категорий (`categories-tree`, как сейчас).
- Produces (`catalogMenu.ts`): `filterMakes(makes: MakeList[], query: string): MakeList[]`.
  - Сравнение без регистра и `ё`/`е` по `name` и `slug`. Пробелы по краям обрезаются, пустой запрос возвращает все марки.
  - Сначала идут марки, у которых название начинается с запроса, затем остальные совпадения. Внутри групп сохраняется исходный порядок.
- Produces (`CatalogMenu.vue`) — окно (`v-dialog`, ширина до 1100 px, высота до 80vh; на экране уже 600 px — во весь экран). Пропы `modelValue: boolean`, событие `update:modelValue`. Внутри:
  - **Слева** — поле «Марка или модель» (автофокус на компьютере), под ним прокручиваемый список марок: логотип (`logo`, если нет — круг с первой буквой), название, `count` справа. Выбранная марка подсвечена. На компьютере марка выбирается наведением и кликом, на телефоне — касанием.
  - **Справа** — заголовок «Лекала для <Марка>», ссылка «Все модели <Марка> →» (`make.path`) и кнопка закрытия ✕. Ниже — сетка плиток моделей: фото (`image`, нет — иконка `mdi-car-side`), название, число товаров. Плитка — ссылка на `model.path`. Модели марки грузятся при первом выборе и кэшируются на время жизни страницы. Пока идёт загрузка — скелетоны; ошибка — текст «Не удалось загрузить модели» и кнопка «Повторить».
  - **Внизу левой колонки** — блок «Разделы каталога»: корни дерева категорий ссылками со счётчиком. Так категории остаются доступны из окна.
  - **На телефоне** — один столбец: сначала список марок, после выбора марки — её модели и кнопка «← Все марки».
  - При открытии выбрана первая марка из отфильтрованного списка. Если по запросу «Марка или модель» нет марок — текст «Ничего не нашлось» и ссылка «Искать «<запрос>» по сайту» → `/search/?q=`.
  - Клик по ссылке, Esc и ✕ закрывают окно.
  - Список марок грузится при первом открытии (`useAsyncData('cars-makes', …, { immediate: false })`).
- Вид — по образцу jootoon.ru (тёмная плашка + жёлтые акценты) в цветах Lekala: поверхность `surface`, акцент `primary`, рамка выбранной плитки `primary`. Обе темы.

- [ ] **Step 1: Тест.** `tests/catalogMenu.test.ts`:
  - `filterMakes(makes, '')` возвращает все марки;
  - `'  ai '` → AITO;
  - `'ЁЛКА'` находит «Елка»;
  - при запросе `'a'` марки на «A» идут раньше марок, где «a» в середине;
  - поиск по `slug` (`'alfa-romeo'`) находит «Alfa Romeo».
- [ ] **Step 2:** Запустить. Ожидается: FAIL.
- [ ] **Step 3:** Реализация.
- [ ] **Step 4:** Запустить `pnpm test` и `pnpm build`. Ожидается: OK. Ручная проверка в Chrome — за контролёром.
- [ ] **Step 5: Коммит.** `Фронтенд: окно «Каталог» с подбором марка → модель, как у JooToon`

### Task 11: Исправления по проверке в Chrome

Источник: `.superpowers/sdd/2026-12-08-storefront-frontend/controller-findings.md`, пункты 1–15. Здесь — решения по каждому. Задача меняет и бэкенд (`backend/storefront/`), и фронтенд.

**Files:**
- Backend: `backend/storefront/search.py`, `backend/storefront/serializers.py`, `backend/storefront/views_cars.py`, `backend/storefront/views_categories.py`, новый `backend/storefront/make_aliases.py`; тесты `backend/storefront/tests/test_search.py`, `test_cars.py`, `test_categories.py`.
- Схема и типы: `frontend/openapi/storefront.yaml`, `frontend/app/types/api.d.ts` (`pnpm schema && pnpm types`).
- Frontend: файлы компонентов, страниц и `utils`, которых касаются пункты; тесты в `frontend/tests/`.

**Бэкенд (TDD, Django-тесты до кода):**
- П. 3: в подсказке машины (`search_vehicles` и её сериализатор) новое обязательное поле `title`: для марки — имя марки, для модели — «<марка> <модель>» («AITO M5»). `name` остаётся как есть.
- П. 14: `MAKE_ALIASES: dict[str, list[str]]` в `make_aliases.py` — ключ slug марки, значения — русские написания в нижнем регистре (toyota: тойота; kia: киа; hyundai: хендай, хундай, хёндэ; mercedes-benz: мерседес, мерс; volkswagen: фольксваген; bmw: бмв; lexus: лексус; nissan: ниссан; mazda: мазда; honda: хонда; mitsubishi: митсубиси, мицубиси; skoda: шкода; audi: ауди; porsche: порше; land-rover: ленд ровер; chery: чери; haval: хавал, хавейл; geely: джили; changan: чанган; exeed: эксид; li-auto: лисян, ли авто; zeekr: зикр; tesla: тесла; lada: лада; voyah: воя; aito: айто; — и для остальных марок из БД, которые встречаются, по смыслу). Ключи, которых нет в БД, просто не срабатывают.
  - `/api/v1/cars/` (`MakeListSerializer`): новое поле `aliases: string[]` (пустой список, если нет).
  - `search_vehicles`: слово запроса, которое является префиксом (≥3 букв, ё = е) русского алиаса, находит марку так же, как её латинское имя; «тойо» → Toyota.
  - `search_vehicles` с одним словом: кроме марок по префиксу ищет и модели по префиксу имени модели (с видимыми связками); порядок — сначала марки, потом модели, всего не больше 10. Запрос «camry» → модель «Toyota Camry».
- П. 11 и 5: `GET /api/v1/categories/?depth=1` — только корни, у каждого `children: []`; без параметра — полное дерево, как сейчас. Схема OpenAPI описывает параметр.

**Фронтенд:**
- П. 2 и 9: Montserrat задаётся глобально (`html, body`, `.v-application`, `.v-overlay-container`), заголовки h1–h3 на страницах машин тоже Montserrat.
- П. 1 и 13: счётчики в окне «Каталог» — `white-space: nowrap; flex-shrink: 0`. «Разделы каталога» уходят из низа левой колонки: сверху левой колонки переключатель «Марки | Разделы» (две вкладки), список марок занимает всю высоту колонки.
- П. 4: на ширине < 600 px верхняя полоса шапки — одна строка: телефон иконкой-ссылкой `tel:` и переключатель темы без подписей.
- П. 5 и 11: корни категорий грузятся одним `useAsyncData('categories-roots')` из `?depth=1` и при SSR (ждать на сервере), их используют подвал, главная, окно «Каталог» и `/catalog/`. Ленивая загрузка по IntersectionObserver и полное дерево убираются (полное дерево сейчас нигде не нужно). В SSR-HTML любой страницы подвал содержит ссылки на корни категорий.
- П. 6: `error.vue` обёрнут в `<NuxtLayout>` — на странице ошибки есть шапка и подвал.
- П. 7: если `production_time` содержит «заказ» (без учёта регистра), показывать только его, без «Под заказ ·». Вынести в чистую функцию с тестом.
- П. 8: у ленты миниатюр галереи скрыт системный скроллбар (`scrollbar-width: none` и `::-webkit-scrollbar { display: none }`), прокрутка остаётся.
- П. 10: «Зона оклейки» на ширине < 960 px — одна горизонтальная прокручиваемая строка чипов.
- П. 12: на десктопе окно «Каталог» выпадает под шапкой: верх окна = низ шапки (`--app-header-height` или измеренная высота), по горизонтали по контейнеру шапки, затемнение ниже шапки. На телефоне — как сейчас, во весь экран.
- П. 14: фильтр «Марка или модель» в окне учитывает `aliases` марок (`filterMakes` — тест: «тойо» находит Toyota, «мерс» — Mercedes-Benz). Если марок не нашлось и в запросе ≥ 2 символа — запрос `/api/v1/search/?q=…` и список найденных моделей по `title` со ссылками на `path`; пусто — «Ничего не нашлось».
- П. 15: на телефоне после выбора марки фокус ставится на кнопку «← Все марки»; у заголовков рамка фокуса только при `:focus-visible`.

- [ ] **Step 1:** Тесты бэкенда (title, aliases, «тойо», «camry», depth=1) и фронтенда (filterMakes с алиасами, функция срока изготовления). Запустить — FAIL.
- [ ] **Step 2:** Реализация бэкенда, `pnpm schema && pnpm types`, реализация фронтенда.
- [ ] **Step 3:** `cd backend && ../.venv/Scripts/python.exe manage.py test --keepdb`, `cd frontend && pnpm test && pnpm build`. Ожидается: OK. Ручная проверка в Chrome — за контролёром.
- [ ] **Step 4: Коммит.** `Витрина: исправления по проверке в Chrome — шрифт, окно «Каталог», поиск по-русски, корни категорий в SSR`

### Task 12: Отложенные мелочи итоговой проверки

Источник: строки `Final: minor (deferred)` в ledger. Пакеты уже поставил контролёр: `nh3==0.3.8` (в `.venv` и `backend/req.txt`) и `@fontsource-variable/montserrat` (в `frontend/package.json`). Новых зависимостей не добавлять. Бэкенд меняется только в `backend/storefront/` и `backend/pages/`.

**Решения (каждое — тест до кода):**
- M1. `slugSegment(value: unknown): string` в `frontend/app/utils/routeSlug.ts`: пропускает `/^[a-z0-9][a-z0-9_-]*$/i`, иначе бросает `createError({ statusCode: 404, fatal: true })`. Применить ко всем динамическим параметрам: `cars/[make]`, `[model]`, `[generation]`, `[product]`, `product/[slug]`, `info/[slug]`. Тест: `'..'`, `'.'`, `'a/b'`, `'%2e'`, `''` → 404; `'aito-m5'`, `'i_2'` → как есть.
- M2. `search._patterns_with_make_aliases`: латинское имя марки вставлять с границами слова PostgreSQL (`\y…\y`). Тест: марка «RAM» с алиасом «рам» и товар «Volkswagen Teramont» — запрос «рама» его не находит; «тойоту» по-прежнему находит Toyota.
- M3. Подсказки марок (`_make_prefix_matches`) сравнивают алиас с `stem(word)`, как `_alias_slugs`. Тест: «тойоту» → подсказка Toyota.
- M4. `resolveTheme`: при `pref=system` подсказка `Sec-CH-Prefers-Color-Scheme` важнее cookie `lekala_theme_resolved`; cookie — только без подсказки. Тест в `theme.test.ts`.
- M5. `sitemap.xml` и `robots.txt`: адрес сайта из запроса — только в dev (`import.meta.dev`). В production при пустом `NUXT_PUBLIC_SITE_URL` — 503 и сообщение в лог. Чистая функция `resolveSiteUrl(configured, requestOrigin, dev): string | null` с тестом.
- M6. Страница `home` служит блоком «О магазине»: API `sitemap` её не отдаёт (Django-тест), а `/info/home/` даёт 301 на `/`.
- M7. Главная: сбой `/api/v1/pages/home/` (любой статус) скрывает «О магазине», сбой `categories-roots` скрывает блок разделов; 503 — только если не загрузился `/api/v1/home/`.
- M8. Список товаров: если в адресе был `zone` или `page > 1`, а API ответил 404 — 302 на тот же путь без `zone` и `page` (сортировка сохраняется). Без них 404 остаётся 404. Тест на чистую функцию разбора.
- M9. Пагинация — ссылки `<a href="?page=N">` (NuxtLink), а не кнопки; страница 1 — без `page`. Canonical страницы N ≥ 2 — путь с `?page=N` (без фильтров); страница 1 — как сейчас. Тест на функции адреса страницы и canonical.
- M10. Django: `content` инфостраниц и «О магазине» в API проходит `nh3.clean` (теги по умолчанию nh3 плюс `class` у всех тегов не нужен — только умолчания). Ссылка баннера в API — только если начинается с `/` (но не `//`) или `http://`/`https://`, иначе `null`; в модели `Banner.clean()` — та же проверка с понятной ошибкой в админке. Django-тесты: `<script>`, `onclick`, `javascript:` вырезаны; баннер с `javascript:alert(1)` → `link: null`.
- M11. Montserrat из `@fontsource-variable/montserrat` (CSS в `nuxt.config.ts`), ссылки на Google Fonts и preconnect убрать. Семейство — `'Montserrat Variable', 'Montserrat', sans-serif` везде, где сейчас `Montserrat`.
- M12. Страница ошибки 503 не ждёт меню: layout при `useError()` со статусом 503 не запрашивает `pages-menu` и `categories-roots` (рисует шапку и подвал без них). Цель: при подвисшем API ответ 503 за один тайм-аут (≈5 с).
- M13. Окно «Каталог»: если поиск по маркам ничего не нашёл, справа остаётся последняя выбранная марка (не пустая панель «Каталог»).

- [ ] **Step 1:** Тесты по каждому пункту (Django и `frontend/tests/`) — FAIL.
- [ ] **Step 2:** Реализация; `pnpm schema && pnpm types`, если поменялась схема.
- [ ] **Step 3:** `cd backend && ../.venv/Scripts/python.exe manage.py test --keepdb`, `cd frontend && pnpm test && pnpm build` — OK. Ручная проверка — за контролёром.
- [ ] **Step 4: Коммит.** `Витрина: проверка адресов, безопасный HTML, локальный шрифт, пагинация ссылками и мелкие правки`

## Часть 4.0 (дизайн `docs/superpowers/specs/2026-12-09-lekalappf-purchase-design.md`, раздел 4): «Новинки» и статические страницы как у JooToon

Образец: `D:\Work\Python\jootoonAll` (только читать). Главная JooToon — блок «Наша продукция»
(`jootoonFront/src/componets/HomePage.jsx`, сортировка `-ctime`); страницы — `jootoon/pages/`
(`initial_content/*.html`, миграция `0002`, `sanitize.py`).

Review Focus части 4.0:
1. Старые товары без даты появления — в «Новинках» после новых, порядок стабилен (по `pk` убыв.).
2. Страница из списка снята с публикации или удалена в админке — `/delivery/` и др. дают обычную 404, не 500.
3. Старые ссылки `/info/delivery/` и т. п. — 301 на `/delivery/`; прочие `/info/<slug>/` работают как раньше.
4. «Показать ещё» на последней странице исчезает; ошибка подгрузки — сообщение и кнопка «Повторить», уже показанные карточки остаются.
5. Неизвестный адрес верхнего уровня (`/no-such-page/`) — 404, а не попытка загрузить страницу из API.

### Task 13: Блок «Новинки» на главной

**Files:** `backend/catalog/models.py` (+ миграция `catalog`), `backend/storefront/views_products.py`, `backend/storefront/tests/test_products.py`; `frontend/app/utils/home.ts`, `frontend/app/pages/index.vue`, новый `frontend/app/components/NewProducts.vue`, `frontend/tests/home.test.ts`, `frontend/tests/ssr-smoke.mjs`; схема и типы (`pnpm schema && pnpm types`).

**Interfaces:**
- Produces: `Product.created_at: DateTimeField(auto_now_add=True, null=True, db_index=True)` — у существующих строк `NULL`; порядок `ordering=new` в `GET /api/v1/products/` = `created_at` убыв. с `NULL` в конце, затем `pk` убыв. `ORDERINGS` = `name`, `price`, `-price`, `new`; по умолчанию по-прежнему `name`.
- Produces (frontend): `NEW_PRODUCTS_PAGE_SIZE = 12`, `newProductsQuery(page: number) → { ordering: 'new', page, page_size: 12 }` в `utils/home.ts`.

- [ ] **Step 1: Тесты.** Django: `test_ordering_new_puts_recent_first_and_undated_last` (три товара: с датой позже, с датой раньше, без даты → именно в таком порядке; два товара без даты — больший `pk` первым); `test_unknown_ordering_still_400`. Frontend: `newProductsQuery(2)` → `{ ordering: 'new', page: 2, page_size: 12 }`. ssr-smoke: на `/` есть `<h2…>Новинки</h2>` и хотя бы одна ссылка на `/product/…/` внутри блока.
- [ ] **Step 2:** Запустить — FAIL.
- [ ] **Step 3: Реализация.** Поле и миграция (только `AddField`, без заполнения). Порядок `new`. На главной под «Подбор по автомобилю» — секция «Новинки»: SSR грузит первую страницу через `useAsyncData('home-new-products')`, карточки — тот же компонент карточки, что в каталоге (`ProductResults`/карточка товара), сетка как в каталоге. Под сеткой кнопка «Показать ещё» (догружает следующую страницу и дописывает в конец; на последней странице не показывается; ошибка — текст «Не удалось загрузить товары» и «Повторить») и ссылка «Весь каталог →» на `/catalog/`. Сбой первой загрузки скрывает секцию (как «О магазине», задача 12, M7), а не роняет главную.
- [ ] **Step 4:** `cd backend && ../.venv/Scripts/python.exe manage.py test --keepdb`, `cd frontend && pnpm test && pnpm build` — OK.
- [ ] **Step 5: Коммит.** `Витрина: блок «Новинки» на главной, сортировка товаров «сначала новые»`

### Task 14: Статические страницы как у JooToon

**Files:** `backend/storefront/paths.py`, `backend/storefront/tests/test_pages.py`, `backend/pages/initial_content/*.html` (новые), миграция `backend/pages/migrations/0002_initial_pages.py`; `frontend/app/utils/staticPages.ts` (новый), `frontend/app/pages/[staticPage].vue` (новый), `frontend/app/pages/info/[slug].vue`, `frontend/app/components/AppFooter.vue`, `frontend/tests/staticPages.test.ts`, `frontend/tests/ssr-smoke.mjs`.

**Interfaces:**
- Produces (backend): `TOP_LEVEL_PAGE_SLUGS = ("delivery", "payment", "about", "contact", "wholesale", "rules", "policy")` в `storefront/paths.py`; `page_path(page)` → `/<slug>/` для этих slug, иначе `/info/<slug>/` (так же для меню, sitemap и `seo.canonical`).
- Produces (frontend): `TOP_LEVEL_PAGES` (тот же список), `isTopLevelPage(slug: string): boolean`, `staticPagePath(slug: string): string` в `utils/staticPages.ts`.

Страницы (slug — заголовок — в меню/порядок):
`delivery` — «Доставка и возврат» — да/10; `payment` — «Заказ и оплата» — да/20; `wholesale` — «Оптовикам» — да/30; `about` — «О компании» — да/40; `contact` — «Контакты» — да/50; `rules` — «Договор-оферта» — нет; `policy` — «Политика в отношении обработки персональных данных» — нет.

- [ ] **Step 1: Тесты.** Django: `page_path` для `delivery` → `/delivery/`, для `foo` → `/info/foo/`; после миграций есть все 7 страниц, опубликованы, `content` не пустой, не содержит `JooToon`, `доводчик`, `<script`; в `rules` и `policy` есть «Прокопов» и «402916149469»; меню (`GET /api/v1/pages/`) — 5 страниц в указанном порядке с путями верхнего уровня; sitemap содержит `/delivery/` и не содержит `/info/delivery/`. Frontend: `isTopLevelPage('delivery')` → true, `('cars')` → false; `staticPagePath('payment')` → `/payment/`, `('other')` → `/info/other/`. ssr-smoke: `/delivery/` 200 с `<h1`; `/info/delivery/` → 301 на `/delivery/`; `/no-such-page/` → 404.
- [ ] **Step 2:** Запустить — FAIL.
- [ ] **Step 3: Реализация.**
  - Тексты `initial_content/<slug>.html` — по образцу файлов JooToon (`delivery`, `payment`, `wholesale`, `rules`, `policy`) той же структуры, переписанные под Lekala: товар — готовые лекала и защитные плёнки PPF, изготавливаются под заказ; продавец/оператор — ИП Прокопов Денис Сергеевич, ИНН 402916149469, ОГРН 308402914000048, 248008, г. Калуга, ул. Механизаторов, 40; телефон +7 (900) 572-92-29; почта infolppf@mail.ru; доставка — службы доставки через ApiShip из Калуги и самовывоз по согласованию с менеджером; оплата — картой онлайн (CloudPayments) или по счёту для организаций. `about` и `contact` — коротко: кто мы, контакты, реквизиты, часы Пн–Пт 9:00–18:00. Никаких цен доставки, сроков и условий, которых нет в этом списке: где JooToon называет конкретику — общая формулировка «уточняйте у менеджера».
  - Миграция `0002` создаёт страницы через `get_or_create` по slug (существующие не трогает), HTML — через `nh3.clean`.
  - `[staticPage].vue`: если `!isTopLevelPage(slug)` — 404 до запроса к API; иначе как `info/[slug].vue` (общий компонент страницы вынести, не копировать). `info/[slug].vue`: для slug из списка — 301 на `staticPagePath(slug)`.
  - Подвал: колонка «Покупателям» — страницы меню из API; внизу подвала ссылки «Договор-оферта» и «Политика конфиденциальности» на `/rules/` и `/policy/`.
- [ ] **Step 4:** Django-тесты, `pnpm test`, `pnpm build` — OK. Ручная проверка — за контролёром.
- [ ] **Step 5: Коммит.** `Витрина: статические страницы как у JooToon — доставка, оплата, оптовикам, о компании, контакты, оферта, политика`
