# CSP и заголовки безопасности

## Как устроено

- **nginx** (`deploy/nginx/lpff.ru.conf`) ставит всем ответам `X-Content-Type-Options: nosniff`,
  `X-Frame-Options: DENY`, `Referrer-Policy` (по умолчанию `strict-origin-when-cross-origin`,
  страница может задать свою), `Strict-Transport-Security`, `Permissions-Policy` и базовую
  принудительную CSP `base-uri 'self'; object-src 'none'; frame-ancestors 'none'`.
- **Nuxt** (`frontend/server/plugins/csp.ts`, политика в `frontend/server/utils/csp.ts`) ставит
  страницам витрины полную политику с nonce. Nonce создаётся на каждый ответ и ставится только
  в теги `<script>`, которые собирает сам Nuxt (`<head>` и конец `<body>`: `window.__NUXT__`,
  высота шапки, модули сборки). Разметку страницы не трогает: скрипт, попавший в неё из данных,
  nonce не получит.
- Режим — `NUXT_CSP_MODE` в `/etc/lekala/frontend.env`: `report` (по умолчанию,
  `Content-Security-Policy-Report-Only`) или `enforce`. Смена — `dc up -d --no-deps frontend`.
- Браузеры шлют отчёты на `/csp-report/` (`report-uri` и `Reporting-Endpoints`). Nuxt пишет
  по строке на нарушение в журнал витрины: `grep CSP /opt/lekala-data/logs/nuxt/nuxt.log`. Адреса без запроса,
  токен оплаты в пути скрыт. nginx ограничивает 30 отчётов в минуту с адреса.

## Проверка совместимости (20.12.2026)

Headless Chrome, событие `securitypolicyviolation`, политика Report-Only.

| Сценарий | До nonce (прод) | С nonce (локальная сборка) |
|---|---|---|
| Главная, каталог, марки, статические страницы, поиск | 2 нарушения: `window.__NUXT__` и высота шапки | 0 |
| Вход, регистрация, восстановление пароля | те же 2 | 0 |
| Карточка с видео Rutube, VK Видео, YouTube (плеер открыт) | те же 2, плееры загрузились | — |
| Корзина + Яндекс Карты (карта, плитки, геокодер) + окно CloudPayments | те же 2, карта и окно оплаты открылись | 0 |
| Фото и WebP (`/thumb/`, `/media/`), шрифты (свои файлы) | 0 | 0 |
| Страница 404 | 0 | 0 |

- Vue, Vuetify и гидратация не используют `eval`, нарушений `unsafe-eval` нет.
- Vuetify ставит стили в атрибуты `style`, поэтому `style-src 'unsafe-inline'` остаётся.
  Для стилей это допустимо: исполнять код через них нельзя.
- Окно CloudPayments и 3-D Secure работают внутри фрейма `widget.cloudpayments.ru`. Его
  содержимое подчиняется политике CloudPayments, наша ограничивает только сам фрейм.
- Яндекс Метрика на сайте не включена (нет `NUXT_PUBLIC_YANDEX_METRIKA_ID`), поэтому вживую не
  проверялась. Источники по документации Метрики есть в политике: `mc.yandex.ru`, `yastatic.net`,
  `mc.yandex.com`, `blob:` для вебвизора.
- JSON-LD и данные Nuxt (`type="application/json"`, `application/ld+json`) не исполняются,
  CSP их не касается.

## Персональные страницы

| Страница | Cache-Control | Referrer-Policy | Индексация |
|---|---|---|---|
| `/cart/`, `/checkout/result/`, `/account/…` | `private, no-store` | по умолчанию | noindex |
| `/pay/<token>/` | `private, no-store` | `no-referrer` | noindex, nofollow |
| `/password-reset/confirm/` | `private, no-store` | `no-referrer` | noindex |
| Любая страница при входе в кабинет | `private, no-store` (профиль в данных гидратации) | — | — |
| API корзины, кабинета, заказов, оплаты | `no-store` (`never_cache`, покрыто тестами) | `same-origin` | — |

## Переход на строгую CSP

1. **Выложено (Report-Only с nonce).** Политика из Nuxt, nginx оставляет базовые запреты.
2. **Наблюдение 1–2 недели.** Раз в несколько дней `grep CSP /opt/lekala-data/logs/nuxt/nuxt.log | cut -d" " -f3- | sort | uniq -c | sort -rn`.
   Отчёты от расширений браузера (`chrome-extension:`, `moz-extension:`) и чужих вставок — шум.
   Нарушения с наших `source=` — исправлять. Пройти вручную: оформление с доставкой и самовывозом,
   оплата по ссылке и из кабинета, счёт PDF, вход/выход, сброс пароля по письму.
3. **Включить Метрику и проверить её** (вебвизор, цели, электронная коммерция) — до строгого режима.
4. **Строгий режим.** `NUXT_CSP_MODE=enforce`, `dc up -d --no-deps frontend`, повторить сценарии.
   Откат — `report` тем же способом, без пересборки.
5. **После.** HSTS `max-age=31536000` (без `includeSubDomains`: почта и поддомены у Timeweb).
   Подавать домен в HSTS preload не нужно.
