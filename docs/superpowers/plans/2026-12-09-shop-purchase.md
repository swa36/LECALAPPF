# Шаг 4а: регистрация, корзина, оформление и оплата — план реализации

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** покупатель на новом lekalappf.ru регистрируется (или покупает без входа), кладёт товары в корзину, выбирает доставку или самовывоз, платит картой или получает счёт — заказ попадает в админку и в 1С.

**Architecture:** бэкенд — новые приложения Django `shop` (покупатель, корзина, заказ, оплата, счёт) и `delivery` (ApiShip, DaData) под `/api/v1/`; логика и проверки переносятся из JooToon (`D:\Work\Python\jootoonAll\jootoon`, только читать: `user/`, `cart/`, `order/`, `delivery/`). Фронтенд — новые страницы Nuxt в стиле уже сделанной витрины. Заказ уходит в 1С существующим `OrderMarketplaceTo1C` (`POST /order`).

**Tech Stack:** Django 5.2 + DRF, Celery, PostgreSQL; Nuxt 4 + Vuetify 3; reportlab (новая зависимость, `reportlab==4.2.5`) и `number_to_string` — как в JooToon — для счёта PDF.

**Spec:** `docs/superpowers/specs/2026-12-09-lekalappf-purchase-design.md` (часть 4а). Основная спецификация сайта — `docs/superpowers/specs/2026-12-08-lekalappf-site-design.md`.

## Global Constraints

- Товар всегда «под заказ»: остаток корзину и заказ **не ограничивает**; количество позиции 1–99.
- Цена, сумма заказа, стоимость доставки и состав платежа считаются **только сервером**; присланное браузером не используется.
- Деньги — `Decimal`, 2 знака; в JSON — числа (`COERCE_DECIMAL_TO_STRING = False` уже стоит).
- Пользователь — стандартный `django.contrib.auth.User` + профиль `shop.Customer` (OneToOne). `AUTH_USER_MODEL` не трогать. Логин — e-mail (хранится в `username` и `email`, в нижнем регистре).
- Вход — **Django-сессия** в HttpOnly cookie на домене сайта (сайт и API на одном домене через nginx), DRF `SessionAuthentication` с CSRF. JWT не делаем: SSR должен рисовать цены покупателя сразу, а сессия это даёт без хранения токенов в JS. — `Ruling` плана: требования JooToon `user/CLAUDE.md` (токен недоступен JS, ошибки входа не раскрывают наличие учётки) выполняются.
- Тип цены покупателя: `retail_price` (по умолчанию), `wholesale_price`, `wholesale_price_2`, `wholesale_price_3` — поля `catalog.Prices`. Ставит менеджер в админке; покупатель только видит. Если цена выбранного типа 0 — берётся `retail_price`.
- Номер заказа сайта: `LP-` + 6 цифр от `pk` (`LP-000123`); он же `Номер` в 1С.
- Заказ в 1С: `Покупатель` = `Сайт: <организация или «Фамилия Имя»>`, `Номер` = номер заказа, `Комментарий` = см. задачу 7, `Товары` — только товары (доставка — строкой в комментарии). Карта — в 1С после оплаты; счёт — сразу.
- Счёт PDF: только товары, доставку оплачивает получатель при получении (как JooToon). Онлайн-оплата: товары + доставка отдельной строкой чека.
- Тексты интерфейса — по-русски, «вы» со строчной.
- Ключи и пароли — только из `.env` (`os.getenv`), с пустым значением по умолчанию; без ключа функция честно недоступна, а не падает 500.
- Внешние HTTP в тестах — только моки. Django-тесты: `cd backend && .venv/Scripts/python.exe manage.py test --keepdb`; фронтенд: `cd frontend && pnpm test && pnpm build`.
- Схема API и типы после изменений бэкенда: `cd frontend && pnpm schema && pnpm types`.
- Коммиты — на русском, в ветку `feature/vehicles-from-1c`.

## Новые настройки (`backend/lekala_ppf/settings.py`, все из окружения)

| Имя | По умолчанию | Для чего |
|---|---|---|
| `SITE_URL` | `http://localhost:3000` | ссылки в письмах |
| `SHOP_MANAGER_EMAILS` | `''` (через запятую) | письма о заказах и заявках |
| `EMAIL_*`, `DEFAULT_FROM_EMAIL` | console backend при `DEBUG` | почта |
| `CLOUDPAYMENTS_PUBLIC_ID`, `CLOUDPAYMENTS_API_SECRET` | `''` | виджет и подпись webhook; пусто — кнопка «Оплатить онлайн» скрыта |
| `CLOUDPAYMENTS_TAXATION_SYSTEM` | `1` (УСН доход) | чек |
| `CLOUDPAYMENTS_VAT` | `None` (без НДС) | чек |
| `APISHIP_BASE_URL`, `APISHIP_API_TOKEN` | `https://api.dev.apiship.ru/v1`, `''` | доставка; пусто — только самовывоз |
| Админка «Настройки доставки» (`delivery.DeliverySettings`, одна запись) | Калуга, ул. Механизаторов, 40, индекс 248008; 500 г, 60×10×10 см + 100 г за позицию сверх первой; самовывоз включён | склад отправки, посылка, самовывоз |
| Админка «Транспортные компании» (`delivery.DeliveryProvider`) | СДЭК, Почта России, DPD включены; Деловые линии выключены | какие службы видит покупатель: до двери / до пункта, розница / опт, скрытые тарифы |
| `DADATA_API_TOKEN` | `''` | подсказки адреса |
| `YANDEX_MAPS_API_KEY` | `''` | карта ПВЗ, фронтенд получает ключ из `/api/v1/delivery/options/`; пусто — список без карты |

## Review Focus

1. Цена изменилась между корзиной и «Оформить» (обмен с 1С обновил прайс, менеджер сменил тип цены) — заказ не создаётся, покупатель видит обновлённую корзину и сообщение «Цены изменились, проверьте заказ» (задача 7: `expected_total`).
2. Товар в корзине ушёл в архив или скрыт — позиция показана «Недоступен», в сумму и заказ не входит; оформление только из доступных (задачи 4, 7).
3. Повторный или поддельный callback CloudPayments — подпись, сумма, номер проверяются; повтор не меняет заказ и не шлёт второе письмо/второй заказ в 1С (задача 8).
4. ApiShip или DaData недоступны/без ключа — оформление работает с самовывозом, сообщение «Доставку сейчас не рассчитать, выберите самовывоз или напишите нам» (задачи 6, 9).
5. Двойное нажатие «Оформить» — один заказ (задача 7: ключ идемпотентности от клиента).

---

### Task 1: Покупатель, цены по типу, сессия

**Files:** `backend/shop/` (новое приложение: `models.py`, `admin.py`, `pricing.py`, `apps.py`, миграция, `tests/`), `backend/lekala_ppf/settings.py`, `backend/storefront/serializers.py`, `backend/storefront/views_*.py`; `frontend/app/composables/useStorefrontApi.ts`, `frontend/app/utils/csrf.ts` (новый), `frontend/tests/csrf.test.ts`.

**Interfaces:**
- Produces: `shop.Customer(user: OneToOne, phone: str, type_price: str choices PRICE_TYPES, inn: str|None, organization: str|None, personal_data_consent_at: datetime|None, policy_revision: str)`; `PRICE_TYPES = ("retail_price","wholesale_price","wholesale_price_2","wholesale_price_3")`.
- Produces: `shop.pricing.price_field(user) -> str` (аноним и без профиля → `retail_price`); `shop.pricing.unit_price(prices: Prices, field: str) -> Decimal` (0 → `retail_price`).
- Produces (frontend): `csrfHeader(cookieString: string) -> Record<string,string>` (`{'X-CSRFToken': ...}` или `{}`); `useStorefrontApi()` на SSR пробрасывает `cookie` запроса, на клиенте шлёт `credentials: 'include'` и CSRF-заголовок для не-GET.

- [ ] **Step 1: Тесты.** `test_price_field_anonymous_is_retail`, `test_price_field_uses_customer_type`, `test_unit_price_falls_back_to_retail_when_zero`; `test_product_card_price_follows_logged_in_customer_type` (клиент `force_login`, тип `wholesale_price`, в `/api/v1/products/` и `/api/v1/products/<slug>/` цена оптовая; без входа — розничная); `test_storefront_responses_vary_on_cookie`. Фронтенд: `csrfHeader('a=1; csrftoken=XYZ')` → `{'X-CSRFToken':'XYZ'}`, `csrfHeader('')` → `{}`.
- [ ] **Step 2:** Запустить — FAIL.
- [ ] **Step 3: Реализация.** Приложение `shop` в `INSTALLED_APPS`; DRF `DEFAULT_AUTHENTICATION_CLASSES = ['rest_framework.authentication.SessionAuthentication']`, убрать `UNAUTHENTICATED_USER: None` (нужен `AnonymousUser`); `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE='Lax'`, `SESSION_COOKIE_SECURE` и `CSRF_COOKIE_SECURE` = `not DEBUG`, `CSRF_TRUSTED_ORIGINS` из окружения. Цены карточек и товара — через `price_field(request.user)` (контекст сериализатора). `Customer` в админке пользователя инлайном; поле типа цены редактирует только админка.
- [ ] **Step 4:** Тесты Django + `pnpm test` + `pnpm build` — OK; ssr-smoke прежний — OK.
- [ ] **Step 5: Коммит.** `Магазин: профиль покупателя, цены по типу покупателя, вход через сессию`

### Task 2: Регистрация, вход, восстановление пароля — API

**Files:** `backend/shop/accounts.py` (сериализаторы и view), `backend/shop/emails.py`, `backend/shop/templates/shop/email/*.txt|html`, `backend/shop/urls.py` (подключить в `storefront` под `/api/v1/account/`), `backend/shop/tests/test_accounts.py`.

**Interfaces:**
- Produces: `POST /api/v1/account/register/` `{email, password, first_name, last_name, phone, inn?, organization?, personal_data_consent: true}` → 201 + вход; `POST login/` `{email,password}` → 200 `Me`; `POST logout/` → 204; `GET me/` → `Me` или 401; `PATCH me/` (`first_name, last_name, phone, inn, organization`); `POST password/change/` `{old_password,new_password}`; `POST password/reset/` `{email}` → всегда 204; `POST password/reset/confirm/` `{uid, token, new_password}` → 204 / 400; `GET csrf/` → 204 и ставит cookie `csrftoken`.
- `Me = {email, first_name, last_name, phone, inn|null, organization|null, price_type: str, price_type_label: str}`.
- Produces: `shop.emails.send_shop_email(template: str, to: list[str], context: dict) -> None`.

- [ ] **Step 1: Тесты.** Регистрация: создаёт `User` (username = email в нижнем регистре) и `Customer` с `personal_data_consent_at`; без согласия — 400; занятый e-mail — 400 «Этот e-mail уже зарегистрирован, войдите или восстановите пароль»; пароль проверяется `validate_password`; ИНН — 10 или 12 цифр, пустые `inn`/`organization` → `null` (как `OrganisationDetailsMixin` JooToon). Вход: неверный пароль и несуществующий e-mail — одинаковые 400 «Неверный e-mail или пароль». Сброс: письмо уходит только существующему, ответ одинаковый (204); подтверждение с неверным токеном — 400; после сброса старый пароль не работает. Троттлинг: 11-я попытка входа за минуту с одного IP — 429. `PATCH me/` не меняет `price_type`. Logout очищает сессию.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Ссылка сброса — `{SITE_URL}/password-reset/confirm/?uid=…&token=…` (`default_token_generator`). DRF `ScopedRateThrottle`: `login` и `password_reset` — `10/min`. Письма: регистрация (приветствие), сброс пароля.
- [ ] **Step 4:** Тесты — OK; `pnpm schema && pnpm types`.
- [ ] **Step 5: Коммит.** `Магазин: регистрация, вход и восстановление пароля — API`

### Task 3: Регистрация, вход, кабинет — страницы

**Files:** `frontend/app/composables/useAuth.ts`, `frontend/app/pages/login.vue`, `register.vue`, `password-reset/index.vue`, `password-reset/confirm.vue`, `account/index.vue`, `frontend/app/components/AppHeader.vue`, `frontend/app/middleware/account.ts`, `frontend/app/utils/authForm.ts`, `frontend/tests/authForm.test.ts`, `frontend/tests/ssr-smoke.mjs`.

**Interfaces:**
- Consumes: API задачи 2.
- Produces: `useAuth() → { me: Ref<Me|null>, refresh(), login(email,password), logout(), register(data) }` (ключ `useState('me')`, загрузка на SSR с cookie запроса); `fieldErrors(apiError) -> Record<string,string>` в `utils/authForm.ts`.

- [ ] **Step 1: Тесты.** `fieldErrors({email:['…'], non_field_errors:['…']})` → `{email:'…', form:'…'}`; ssr-smoke: `/login/` и `/register/` 200 с `<h1`, `/account/` без входа → 302 на `/login/?next=/account/`; `noindex` у всех этих страниц.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Формы как у JooToon `Reg.jsx`/`Auth.jsx`: регистрация — e-mail, имя, фамилия, телефон, пароль, повтор, ИНН и организация (необязательно), чекбокс «Согласен на обработку персональных данных» со ссылкой на `/policy/`. После входа — переход на `next` (только относительный путь, начинается с `/` и не с `//`) или `/account/`. Кабинет: вкладки «Заказы» (наполняет задача 9), «Профиль» (правка, тип цены — только текст «Розничный»/«Оптовый…»), «Пароль». В шапке: иконка «Войти» / «Кабинет».
- [ ] **Step 4:** `pnpm test && pnpm build` — OK, ssr-smoke — OK.
- [ ] **Step 5: Коммит.** `Витрина: регистрация, вход, восстановление пароля и кабинет`

### Task 4: Корзина — API

**Files:** `backend/shop/models.py` (`Cart`, `CartItem`), `backend/shop/cart.py`, `backend/shop/urls.py`, `backend/shop/accounts.py` (слияние при входе), `backend/shop/tests/test_cart.py`.

**Interfaces:**
- Produces: `Cart(user: OneToOne|null, token: UUID unique, updated_at)`; `CartItem(cart, product: FK catalog.Product, applicability: FK vehicles.Applicability|null, quantity 1..99)`, уникальность `(cart, product, applicability)`.
- Produces: `shop.cart.get_cart(request, create: bool) -> Cart|None` (вошедший — по `user`, гость — по `request.session['cart_token']`); `shop.cart.merge_guest_cart(request, user) -> None` (вызывается в login и register до/после `login()` — данные сессии переживают смену ключа; количества складываются с потолком 99).
- Produces: `GET /api/v1/cart/` → `CartView = {items: [{id, product_slug, applicability_id|null, name, article, image|null, path, unit_price, quantity, line_total, available: bool}], total, count}`; `POST /api/v1/cart/items/` `{product: slug, applicability?: id, quantity?: 1}` (повтор — прибавляет); `PATCH /api/v1/cart/items/<id>/` `{quantity}`; `DELETE /api/v1/cart/items/<id>/`; все изменения возвращают `CartView`.

- [ ] **Step 1: Тесты.** Гость добавляет → появилась cookie сессии, `count=1`; повторное добавление → `quantity=2`; `quantity=100` → 400; товар-связка: `name` = `site_name` связки, `path` — её путь; цена — по типу вошедшего покупателя; товар `is_archive=True` → `available=false`, в `total` не входит; чужой `id` позиции → 404; вход гостя с корзиной в учётку с корзиной — позиции слились; несуществующий slug → 400. Остаток 0 — добавление разрешено.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** `name`, `path`, `image` — теми же функциями, что карточки витрины (`storefront.paths`, `storefront.serializers`). Недоступность — те же правила видимости, что у каталога (`visible_products()`/`visible_links()`).
- [ ] **Step 4:** Тесты — OK; `pnpm schema && pnpm types`.
- [ ] **Step 5: Коммит.** `Магазин: корзина для гостей и покупателей`

### Task 5: Корзина — витрина

**Files:** `frontend/app/composables/useCart.ts`, `frontend/app/components/AddToCartButton.vue`, карточка товара в `ProductResults.vue`/`ProductList.vue`, `frontend/app/pages/product/[slug].vue`, страница связки `cars/[make]/[model]/[generation]/[product].vue`, `frontend/app/pages/cart.vue`, `AppHeader.vue`, `frontend/app/utils/cart.ts`, `frontend/tests/cart.test.ts`, `ssr-smoke.mjs`.

**Interfaces:**
- Consumes: API задачи 4.
- Produces: `useCart() → { cart: Ref<CartView|null>, add(productSlug, applicabilityId?), setQuantity(id, q), remove(id), load() }`; `clampQuantity(n: number) -> number` (1..99, нечисло → 1) в `utils/cart.ts`.

- [ ] **Step 1: Тесты.** `clampQuantity(0)`→1, `(150)`→99, `(NaN)`→1, `(3.7)`→3. ssr-smoke: `/cart/` 200, `noindex`, `<h1>Корзина`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Кнопка «В корзину» на карточках каталога, поиска, «Новинок» и на странице товара; после добавления — «В корзине ✓» и ссылка в корзину, счётчик в шапке. `/cart/`: строки с фото, названием-ссылкой, ценой, полем количества (−/+), удалением; недоступные — серым с подписью «Недоступен для заказа»; итог; пустая корзина — «Корзина пуста» и ссылка в каталог. Блок оформления (задача 9) — на этой же странице ниже, как у JooToon «Оформление заказа».
- [ ] **Step 4:** `pnpm test && pnpm build`, ssr-smoke — OK.
- [ ] **Step 5: Коммит.** `Витрина: кнопка «В корзину», корзина и счётчик в шапке`

### Task 6: Доставка — ApiShip и DaData

**Files:** `backend/delivery/` (новое приложение: `clients.py`, `tariffs.py`, `parcel.py`, `views.py`, `urls.py`, `tests/`) — по образцу JooToon `delivery/clients.py`, `tariffs.py`, `views.py`, без `packaging.py` (у товаров Lekala нет веса и размеров); `settings.py`.

**Interfaces:**
- Produces: `delivery.clients.DeliveryUnavailable(Exception)`; `delivery.parcel.order_parcel(item_count: int) -> dict` (`DELIVERY_PARCEL`); `delivery.tariffs.calculate(city_guid: str, pickup_point: bool, item_count: int, declared_value: Decimal) -> list[Tariff]`, `Tariff = {id: int, provider: str, provider_name: str, name: str, price: Decimal, days_min: int|None, days_max: int|None, to_point: bool}`; `delivery.tariffs.find_tariff(...same, tariff_id) -> Tariff|None` (для пересчёта при заказе).
- Produces: `GET /api/v1/delivery/options/` → `{delivery_enabled: bool, pickup: {enabled, address}|null, maps_enabled: bool}`; `GET suggest-cities/?q=` → `[{name, region, city_guid}]`; `GET suggest-address/?q=&city_guid=` → `[{value}]`; `GET points/?city_guid=` → `[{code, provider, address, lat, lon, work_time}]`; `POST calculate/` `{city_guid, to_point}` → `[Tariff]` (по корзине текущего посетителя).

- [ ] **Step 1: Тесты** (HTTP — моки `requests`). Без `APISHIP_API_TOKEN` → `options.delivery_enabled=false`, `calculate` → 503 `{"detail":"Доставку сейчас не рассчитать"}`; ApiShip отвечает 500/таймаут → 503 с тем же текстом; ответ ApiShip с тарифами → список, отсортированный по цене; `order_parcel(1)` → 500 г, `order_parcel(3)` → 700 г; `q` короче 2 символов → `[]` без внешнего запроса; DaData без ключа → `[]`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Тайм-аут внешних запросов 10 с; ответы ApiShip по точкам кешировать в Django cache на 1 час по `city_guid`. Объявленная ценность — сумма корзины.
- [ ] **Step 4:** Тесты — OK; `pnpm schema && pnpm types`.
- [ ] **Step 5: Коммит.** `Доставка: расчёт ApiShip, пункты выдачи и подсказки адреса DaData`

### Task 7: Заказ — создание, письма, админка, 1С

**Files:** `backend/shop/models.py` (`SiteOrder`, `SiteOrderItem`), `backend/shop/orders.py`, `backend/shop/admin.py`, `backend/shop/tasks.py`, `backend/order/tasks.py` (`order_change`), `backend/src/lekala_class/class_1C/ExchangeOrder1CtoMarket.py` (`PLATFORM_MAPPING`), письма, `backend/shop/tests/test_orders.py`.

**Interfaces:**
- Consumes: `get_cart`, `unit_price`, `price_field` (задачи 1, 4); `find_tariff` (задача 6).
- Produces: `SiteOrder(number unique, user|null, email, first_name, last_name, phone, inn|null, organization|null, delivery_method: 'pickup'|'courier'|'point', city, city_guid, address, point_code, point_address, tariff_id, tariff_name, provider, delivery_price, goods_total, total, payment_method: 'card'|'invoice', status: 'new'|'paid'|'canceled', paid_at|null, payment_token: UUID unique, receipt_consent_at|null, comment, exchange_1c: bool, idempotency_key: UUID unique, created_at)`; `SiteOrderItem(order, product, applicability|null, name, article, price, quantity, line_total)`, `related_name='items'`.
- Produces: `POST /api/v1/orders/` `{idempotency_key, first_name, last_name, email, phone, inn?, organization?, delivery: {method, city_guid?, city?, address?, point_code?, tariff_id?}, comment?, payment_method, expected_total, receipt_consent?: bool, personal_data_consent: true}` → 201 `{number, payment_method, payment_token, total}`; 409 `{"code":"prices_changed", "cart": CartView}`; 400 по полям. `GET /api/v1/orders/` (вошедший — свои) и `GET /api/v1/orders/<number>/` (свой) → состав, статус, доставка.
- Produces: `SiteOrder.ready_for_1c` — `payment_method=='invoice' or status=='paid'`; `shop.tasks.send_site_orders_to_1c()` вызывается из `order_change`.

- [ ] **Step 1: Тесты.** Заказ из корзины гостя: номер `LP-000001` вида `^LP-\d{6}$`, позиции с ценой на момент заказа, корзина очищена; `expected_total` не совпал → 409 `prices_changed` и заказ не создан; недоступные позиции в заказ не попадают, а если доступных нет → 400 «В корзине нет товаров для заказа»; тот же `idempotency_key` второй раз → 200 с тем же номером, второго заказа нет; `point`/`courier` — стоимость доставки берётся из `find_tariff`, тариф не найден → 400 «Доставка по выбранному тарифу недоступна, выберите заново»; `pickup` при `SHOP_PICKUP_ENABLED=False` → 400; `card` без `receipt_consent` → 400; `invoice` без ИНН и организации → 400 по полям; у вошедшего покупателя пустые `inn`/`organization` профиля заполняются из заказа со счётом; без `personal_data_consent` → 400. 1С: `prepare_order_data()` для `SiteOrder` → `Покупатель` `"Сайт: ООО Ромашка"` (или `"Сайт: Иванов Иван"`), `Номер` = номер заказа, `СуммаДокумента` = `goods_total`, `Комментарий` содержит телефон, e-mail, ИНН, способ оплаты («Карта онлайн, оплачен» / «Счёт»), доставку (тариф, адрес или пункт, стоимость) и комментарий покупателя; `order_change` не шлёт неоплаченный заказ с картой и шлёт заказ со счётом. Письма: покупателю «Заказ LP-… принят» и менеджерам (`SHOP_MANAGER_EMAILS`) — по одному при создании.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Создание — в `transaction.atomic()` с `select_for_update` корзины; номер — после вставки из `pk`. В `PLATFORM_MAPPING` — ключ `"siteorder"` и необязательный `"comment"` (lambda от заказа), который `_generate_order_comment` использует, если он есть; у `SiteOrder` поля `price` нет — в маппинг добавить `"total_field": "goods_total"` и читать сумму через него (для остальных платформ по умолчанию `price`). Админка: список (номер, дата, покупатель, сумма, оплата, статус, в 1С), фильтры, позиции инлайном, только чтение денег; действие «Отправить в 1С сейчас».
- [ ] **Step 4:** Тесты (новые и `order.tests`, `onec_stub.tests`) — OK; `pnpm schema && pnpm types`.
- [ ] **Step 5: Коммит.** `Магазин: оформление заказа, письма, админка и передача в 1С`

### Task 8: Оплата картой и счёт

**Files:** `backend/shop/payments.py`, `backend/shop/invoice.py`, `backend/shop/invoice_assets/` (шрифт DejaVuSans как в JooToon), `backend/shop/models.py` (`InvoiceSettings` singleton), `backend/shop/views_payments.py`, `backend/req.txt` (`reportlab==4.2.5`, `number_to_string` — версия как в JooToon `pyproject.toml`), `backend/shop/tests/test_payments.py`, `test_invoice.py` — по образцу JooToon `order/public_payment.py`, `order/invoice.py`, `order/views.py` (HMAC).

**Interfaces:**
- Produces: `GET /api/v1/orders/<number>/payment-data/` (свой заказ) и `GET /api/v1/pay/<token>/payment-data/` → `{public_id, description, amount, currency:'RUB', invoice_id: number, account_id: email, receipt: {Items:[…], taxationSystem, email, phone, amounts:{electronic}}}`; оплаченный/отменённый → 409; `GET /api/v1/pay/<token>/` → `{number, status, total, items:[{name, quantity, price}]}` (без ФИО, телефона, e-mail, адреса); `POST /api/v1/payments/cloudpayments/pay/` — webhook (без сессии и CSRF: `authentication_classes = []`, доступ только по подписи) → `{"code":0}`; `GET /api/v1/orders/<number>/invoice/` (свой) и `GET /api/v1/pay/<token>/invoice/` → PDF, любые отказы — 404.
- Produces: `shop.payments.mark_paid(order, amount: Decimal, transaction_id: str) -> bool` (идемпотентно: повтор → `False`, ничего не меняет).

- [ ] **Step 1: Тесты.** Webhook: верная подпись `Content-HMAC` (base64 HMAC-SHA256 сырого тела ключом `CLOUDPAYMENTS_API_SECRET`) + верные `InvoiceId` и `Amount` → `paid`, `paid_at`, письмо «Заказ оплачен» покупателю и менеджеру; неверная подпись → `{"code":13}` и без изменений; чужая сумма → `{"code":12}`; неизвестный номер → `{"code":10}`; повтор того же callback → `{"code":0}`, писем не прибавилось. Чек: строки товаров с ценой и количеством + строка «Доставка» (если > 0), сумма строк = `amount`; `vat` = `CLOUDPAYMENTS_VAT`. Публичная страница не содержит e-mail/телефон/фамилию. Счёт: PDF начинается с `%PDF`, сумма в нём = `goods_total` без доставки; без `InvoiceSettings` → 404; чужой номер → 404.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** `InvoiceSettings` в админке «Реквизиты для счёта» (получатель, ИНН, КПП, адрес, банк, БИК, р/с, к/с, срок действия в днях, ставка НДС или «без НДС», логотип, подпись). QR по ГОСТ Р 56042-2014 — как в JooToon. Ссылка `/pay/<token>/` — в письме покупателю о заказе с картой и в админке заказа.
- [ ] **Step 4:** Тесты — OK; `pnpm schema && pnpm types`.
- [ ] **Step 5: Коммит.** `Магазин: оплата картой через CloudPayments, чек и счёт PDF с QR`

### Task 9: Оформление заказа, оплата и заказы в кабинете — витрина

**Files:** `frontend/app/components/checkout/` (`CheckoutForm.vue`, `DeliveryPicker.vue`, `PointsMap.vue`), `frontend/app/pages/cart.vue`, `frontend/app/pages/checkout/result.vue`, `frontend/app/pages/pay/[token].vue`, `frontend/app/pages/account/orders/[number].vue`, `frontend/app/pages/account/index.vue`, `frontend/app/utils/checkout.ts`, `frontend/app/utils/cloudpayments.ts`, `frontend/tests/checkout.test.ts`, `ssr-smoke.mjs`, `nuxt.config.ts` (`runtimeConfig.public.yandexMapsKey`).

**Interfaces:**
- Consumes: API задач 4, 6, 7, 8; `useAuth`, `useCart`.
- Produces: `validateCheckout(form) -> Record<string,string>` (обязательные: фамилия, имя, e-mail, телефон, согласие на ПДн; для `invoice` — ИНН 10/12 цифр и организация; для `card` — согласие на чек; для доставки — тариф и город, для пункта — пункт, для курьера — адрес); `phoneDigits(s) -> string` (`+7XXXXXXXXXX` или `''`); `openCloudPaymentsWidget(data) -> Promise<'success'|'fail'>` (скрипт `https://widget.cloudpayments.ru/bundles/cloudpayments.js` грузится по требованию).

- [ ] **Step 1: Тесты.** `validateCheckout` — по одному случаю на каждое правило выше и полностью заполненная форма → `{}`; `phoneDigits('8 (900) 572-92-29')` → `'+79005729229'`, `('123')` → `''`. ssr-smoke: `/checkout/result/?status=invoice&number=LP-000001` 200 `noindex`; `/pay/00000000-0000-0000-0000-000000000000/` → 404.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Под корзиной, как у JooToon: «Получатель» (для вошедшего — из профиля), «Способ получения» — вкладки «Доставка»/«Самовывоз» (доставка: город с подсказками → тарифы курьером и до пункта → пункт на карте Яндекса или списком без ключа карты, адрес с подсказками для курьера), «Комментарий к заказу», согласия, итог (товары + доставка), кнопки «Оплатить онлайн» (если есть `public_id`) и «Получить счёт». После создания: карта → виджет CloudPayments → `/checkout/result/?status=paid|fail&number=…` (при `fail` — кнопка «Оплатить ещё раз»); счёт → `/checkout/result/?status=invoice&number=…` со ссылкой «Скачать счёт». Ответ 409 `prices_changed` — обновить корзину и показать «Цены изменились, проверьте заказ». `idempotency_key` — `crypto.randomUUID()` один на попытку, кнопка блокируется на время запроса. `/pay/<token>/` — номер, состав, сумма, согласие на чек, «Оплатить». Кабинет «Заказы»: список и страница заказа со статусом, «Оплатить» для неоплаченного с картой, «Скачать счёт» для счёта.
- [ ] **Step 4:** `pnpm test && pnpm build`, ssr-smoke — OK.
- [ ] **Step 5: Коммит.** `Витрина: оформление заказа, оплата, счёт и заказы в кабинете`

### Task 10: Формы «Оптовикам» и обратной связи

**Files:** `backend/shop/forms_api.py`, `backend/shop/models.py` (`Inquiry`), `backend/shop/admin.py`, `backend/shop/tests/test_inquiries.py`; `frontend/app/components/InquiryForm.vue`, `frontend/app/pages/[staticPage].vue` (форма под текстом `/wholesale/` и `/contact/`), `frontend/tests/inquiry.test.ts`.

**Interfaces:**
- Produces: `Inquiry(kind: 'wholesale'|'feedback', name, phone, email, company, city, message, created_at)`; `POST /api/v1/inquiries/` `{kind, name, phone?, email?, company?, city?, message, personal_data_consent: true, website: ''}` → 201.

- [ ] **Step 1: Тесты.** Нужен телефон или e-mail — иначе 400; без согласия — 400; заполненное скрытое поле `website` → 201 без сохранения и письма (ловушка для ботов); троттлинг `5/hour` на IP; письмо менеджерам с типом заявки в теме. Фронтенд: `inquiryKindForSlug('wholesale')` → `'wholesale'`, `('contact')` → `'feedback'`, `('delivery')` → `null`.
- [ ] **Step 2:** FAIL.
- [ ] **Step 3: Реализация.** Заявки — в админке «Заявки с сайта» (только чтение). После отправки — «Спасибо! Менеджер свяжется с вами».
- [ ] **Step 4:** Тесты, `pnpm test && pnpm build` — OK.
- [ ] **Step 5: Коммит.** `Магазин: заявки «Оптовикам» и обратная связь`

---

## Перед выкладкой (не задача плана, список владельцу)

Договор CloudPayments и касса (`CLOUDPAYMENTS_*`, система налогообложения и НДС), токен ApiShip и подключённые службы, ключи DaData и Яндекс Карт, SMTP, реквизиты в «Реквизиты для счёта», вес и размер посылки, самовывоз и транспортные компании — в админке «Доставка», адреса менеджеров для писем. В webhook CloudPayments в личном кабинете указать `https://lekalappf.ru/api/v1/payments/cloudpayments/pay/`.
