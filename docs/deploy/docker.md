# Прод lekalappf.ru в Docker

Раскладка как в jootoon: код отдельно, данные отдельно, секреты отдельно.

| Где | Что |
|-----|-----|
| `/opt/lekala` | рабочая копия git (`git@github.com:swa36/LECALAPPF.git`, ветка `master`) — только код |
| `/opt/lekala-data/media` | фото, видео, OG-картинки (≈23 ГБ) |
| `/opt/lekala-data/static` | результат `collectstatic` (в git его нет) |
| `/opt/lekala-data/feeds` | XML-фиды Авито и Али (в контейнере — `feed_for_marketplace/`) |
| `/opt/lekala-data/json` | выгрузки и отладочные ответы 1С/маркетплейсов |
| `/opt/lekala-data/logs/{backend,celery,nuxt,nginx}` | логи; в контейнере своя папка — `/app/logs` |
| `/opt/lekala-data/nuxt-assets/_nuxt` | JS и CSS витрины всех сборок за 180 дней: `deploy.sh` копирует сюда каждую сборку, nginx отдаёт `/_nuxt/` отсюда, чтобы старые чанки не давали 404 роботам и открытым вкладкам |
| `/opt/lekala-data/legacy` | архив: старые файлы `src/WBData`, `src/OzonData`, логи до Docker |
| `/var/cache/lekala-thumbs` | кеш nginx уменьшенных WebP фото (до 2 ГБ, можно удалить — соберётся заново) |
| `/var/backups/lekala` | дампы базы (`deploy.sh` снимает перед каждой выкладкой, хранит 10) |
| `/var/backups/lekala-daily` | ежедневно в 03:15 дамп базы и папка `blog-<дата>` с фото статей, хранение 14 дней, доступ только у root |
| `/etc/lekala/backend.env` | секреты Django (в контейнере — `lekala_ppf/.env`, только чтение) |
| `/etc/lekala/frontend.env` | переменные Nuxt (`NUXT_PUBLIC_SITE_URL` и др.) |

- Postgres 16, Redis, nginx, certbot — на сервере, не в контейнерах.
- Контейнеры (сеть хоста): `backend` (gunicorn, 127.0.0.1:8000), `celery` (очереди celery, catalog, images),
  `celerybeat` (ровно один!), `frontend` (Nuxt, 127.0.0.1:3000).
- Код запечён в образы, процессы работают не от root (бэкенд — UID 10001, витрина — UID 1000 `node`).
  Поправить код на сервере «на живую» нельзя: выкладка только через `./deploy.sh`.
- Данные подключаются в контейнеры по прежним путям внутри `/app`, поэтому код о раскладке не знает.
- Сайт lekalappf.ru открыт с 20.12.2026; админка без пароля nginx, на секретном адресе `ADMIN_URL_PATH` из `/etc/lekala/backend.env` (в git его нет); `/admin/` — 404. Правила nginx для неё `deploy.sh` пишет в `/etc/nginx/snippets/lekala-admin.conf`.
- lpff.ru отдаёт то, что забирают маркетплейсы: фиды `/avito/`, `/ali/`, `/thumb/` и `/media/` — на фото
  ссылаются фиды (~70 тыс. ссылок `http://lpff.ru/media/…`), их же по адресу скачивает WB.
  Остальное — 301 на lekalappf.ru. Сертификат lekalappf.ru выпущен через webroot `/var/www/letsencrypt`.
- Логи (как в newVDF): текущий день — в корне папки сервиса, прошлые — в подпапках `YYYY-MM-DD`,
  старше 30 дней удаляются. django.log и celery_*.log ротирует приложение (`lekala_ppf/log_handlers.py`),
  gunicorn, Nuxt и nginx — logrotate (`deploy/logrotate/lekala.conf`).

Короткая запись ниже: `dc` = `docker compose -f /opt/lekala/deploy/docker-compose.yml`.

## Контроль работы сайта

Юниты из `deploy/systemd` устанавливаются в `/etc/systemd/system` отдельно от deploy.sh.
После изменения файлов проверьте `systemd-analyze verify`, выполните `systemctl daemon-reload`,
затем `systemctl enable --now lekala-backup.timer lekala-watch.timer`.
Первая выкладка раздела «Статьи» — `docs/articles.md`.
Проверка каждые пять минут ожидает 200 от витрины lekalappf.ru и 200 у входа в админку по секретному адресу, работающие сервисы, минимум 2 ГиБ свободного
места, свежий ежедневный дамп и отсутствие оплат, ожидающих 1С более 15 минут.
Ошибки видны в `systemctl --failed` и `journalctl -u lekala-watch -u lekala-backup`.
Для внешнего оповещения подключите наблюдение за этими юнитами с другого хоста.
Фото статей (`/opt/lekala-data/media/blog`) копируются жёсткими ссылками: это защита от удаления, но не от потери диска.
Вернуть их: `cp -a /var/backups/lekala-daily/blog-<дата>/. /opt/lekala-data/media/blog/`.
Дампы на хосте недоступны из контейнеров. Для восстановления после потери диска нужны
копии БД и media вне этого сервера.

До смены DNS команда `dc run --rm --no-deps backend python manage.py collect_bitrix`
обходит публичные страницы с паузой 20 секунд и сохраняет прогресс в
`/opt/lekala-data/json/bitrix-catalog.json`. Повторный запуск продолжает сбор.
Перенесите этот файл при переезде. Редиректы товаров требуют единственного совпадения
названия в видимом ассортименте. Товар на несколько поколений ведёт на страницу у самого
раннего поколения. Неоднозначные названия разных товаров требуют ручной сверки.
Итог переезда 20.12.2026 — `docs/seo/bitrix-map-2026-12-20.md`.

Гостевые ссылки на заказ и счёт действуют `PAYMENT_LINK_DAYS` дней (по умолчанию 7).
В админке в списке заказов доступно действие перевыпуска. Оно сразу отзывает старую ссылку.
HSTS и перенаправление HTTP на HTTPS выполняет nginx. Внутренние проверки и Nuxt используют
HTTP на loopback, поэтому W004 и W008 отключены в `SILENCED_SYSTEM_CHECKS` и сверяются по внешнему
HTTPS-ответу. Остальные предупреждения `check --deploy` останавливают `./deploy.sh` после сборки,
до миграций и перезапуска: продолжает работать прежняя версия.

## Изменение настроек

`backend.env` подключён в backend, celery и celerybeat файлом и читается при запуске процесса.
Compose изменений этого файла не видит: `dc up -d backend` ответит «up-to-date» и ничего не применит.
А gunicorn, перезапуская воркеры (`--max-requests`), будет подхватывать новый файл по частям —
часть запросов со старыми настройками, часть с новыми. Поэтому после правки сразу:

    dc up -d --no-deps --force-recreate backend celery celerybeat
    dc exec backend python manage.py check_runtime

`check_runtime` печатает действующие настройки без секретов (`DEBUG`, `ADMIN_REQUIRE_OTP`,
`CLOUDPAYMENTS_ALLOW_TEST_MODE`, флаги Secure cookie, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
`SITE_URL`, надёжность `SECRET_KEY`, наличие ключей CloudPayments) и сверяет работающий gunicorn:
страница входа в админку с одноразовым кодом, флаг Secure у cookie, отсутствие отладочной страницы.
Если `backend.env` изменён после запуска контейнера или сервер расходится с файлом — код выхода 1
и подсказка. `./deploy.sh` пересоздаёт эти контейнеры при каждой выкладке и печатает ту же сводку.

`frontend.env` подключён через `env_file`: его изменения Compose видит, достаточно
`dc up -d --no-deps frontend`. Пересборка образов для смены настроек не нужна.

## Вход администраторов

Админка требует пароль и одноразовый код, когда в backend.env задано `ADMIN_REQUIRE_OTP=True`.
Устройства выдаёт команда в терминале сервера (QR и ключ в админке скрыты):

    dc run --rm backend python manage.py otp_enroll <логин>

Команда показывает QR для приложения (Яндекс Ключ, Google Authenticator и т. п.), просит ввести
код из приложения и только после верного кода сохраняет телефон. Затем выдаёт 10 резервных кодов,
каждый действует один раз. Храните их отдельно от телефона, не пересылайте QR, ключ и коды.

Первое включение:
1. Выложить версию с django-otp (миграции выполняет `./deploy.sh`), `ADMIN_REQUIRE_OTP=False`.
2. Выполнить `otp_enroll` для каждого сотрудника.
3. Задать `ADMIN_REQUIRE_OTP=True`, применить (раздел «Изменение настроек») и проверить вход
   в отдельном браузере. Открытые ранее сессии без кода в админку не пускают.

Вход в два шага: логин и пароль → «Продолжить» → устройство и код.

Потерян или сменён телефон: войти резервным кодом (на втором шаге выбрать «Резервные коды»)
либо попросить другого администратора, затем `otp_enroll <логин> --replace` — старый телефон
и коды перестают действовать. Закончились резервные коды: `otp_enroll <логин> --codes-only`.
Если без доступа остались все: `otp_enroll --replace` из консоли сервера.

## Оплата картой (CloudPayments)

В личном кабинете CloudPayments задайте уведомления:
- **Check** — `https://<домен>/api/v1/payments/cloudpayments/check/`. Приходит до списания:
  сайт отклоняет платёж, если заказ не найден, уже оплачен или отменён, сумма или e-mail
  не совпадают или платёж тестовый. Пока сайт недоступен, CloudPayments отклоняет все платежи.
- **Pay** — `https://<домен>/api/v1/payments/cloudpayments/pay/`. Приходит после списания и
  отмечает заказ оплаченным. Отказ по подписанному Pay (сумма, e-mail, тестовый платёж, заказ
  уже оплачен или не найден) виден в логе и в одном письме менеджерам на транзакцию. Пока письмо
  не ушло (почта недоступна), сайт отвечает ненулевым кодом, и CloudPayments повторяет уведомление
  до 100 раз через 1, 2, 5, 10, 30 минут; после отправки отвечает `{"code": 0}`.
  Деньги по такому платежу проверьте в кабинете и при необходимости верните.

Пока сайт закрыт паролем nginx, уведомления до Django не доходят. Подключайте их после открытия.
Тестовые платежи (TestMode) оплачивают заказы только при `CLOUDPAYMENTS_ALLOW_TEST_MODE=True`:
включите на время приёмки, затем верните `False` и примените (раздел «Изменение настроек»).

## Проверки перед открытием

- Полный SEO-аудит витрины: `docs/deploy/seo-deploy.md`, раздел 6. Запуск с рабочей машины.
  После завершения `collect_bitrix` повторите запуск с прежним отчётом для оставшихся старых ссылок.
- Выполните `nginx -t` перед перезагрузкой конфигурации.
- CSP витрины с nonce ставит Nuxt, режим — `NUXT_CSP_MODE`; отчёты — `grep CSP /opt/lekala-data/logs/nuxt/nuxt.log`.
  Переход на строгий режим — [csp.md](csp.md).
- Единый чек-лист запуска — [production-checklist.md](production-checklist.md).
- После запуска и проверки продления сертификата увеличьте max-age HSTS
  с 86400 до 31536000 в HTTPS-блоке nginx. Проверьте заголовок снаружи.

## Выкладка

    cd /opt/lekala
    ./deploy.sh            # всё: дамп БД, pull, сборка, migrate, collectstatic, запуск, проверки, nginx
    ./deploy.sh -b         # только бэкенд (backend, celery, celerybeat)
    ./deploy.sh -b -m      # бэкенд с миграциями
    ./deploy.sh -f         # только витрина
    ./deploy.sh -m         # только миграции
    ./deploy.sh --rollback <commit>   # откат кода (схема БД не откатывается)

Скрипт отказывается работать, если в рабочей копии есть незакоммиченные или неотслеживаемые файлы, и
если уже идёт другая выкладка. После запуска проверяет `http://127.0.0.1:8000/api/v1/health/ready/`
(бэкенд + база) и `http://127.0.0.1:3000/robots.txt` (витрина); не ответили — пересобирает прежний
коммит. Конфигурации nginx (`deploy/nginx/lpff.ru.conf` → `/etc/nginx/sites-available/lekala`) и
logrotate ставит сам; при ошибке `nginx -t` возвращает прежнюю.

celery при перезапуске дорабатывает текущие задачи до 10 минут — во время обмена с 1С выкладка ждёт.

## Частые команды

    dc ps                                              # состояние и healthcheck
    dc run --rm backend python manage.py <команда>     # manage.py (разовый контейнер)
    dc restart celery                                  # перезапуск без пересборки
    tail -f /opt/lekala-data/logs/celery/celery_worker.log

Долгие команды (`sync_vehicles`, `reconcile_ali --execute`, массовые обновления WB) — в tmux-сессии `LPPF`.

### Машины и зоны, пока 1С их не заполнила

    dc run --rm backend python manage.py prefill_vehicles             # отчёт, база не меняется
    dc run --rm backend python manage.py prefill_vehicles --execute   # записать

Товарам без машин из 1С подбирает поколения по наименованию и каталогу Авито
(`Autocatalog.xml`, из него же берёт машины 1С), товарам без зон ставит зону по папке каталога.
Отчёт `.xlsx` — в `/opt/lekala-data/logs/backend/` (листы «Подобрано», «Не подобрано», «Зоны»).
Повторный запуск безопасен: подбор обновляется, связки и зоны из 1С не трогаются.
1С побеждает сама: как только она пришлёт машины или зоны товара, обмен заменит ими подобранные
(пустой список из 1С подобранное не стирает); поколения и зоны переходят к 1С по коду Авито и по
названию, страницы на сайте остаются те же. В админке у применяемости есть фильтр «Откуда».

## Фото на витрине (WebP)

Витрина показывает не оригиналы из `/media/img/`, а уменьшенные WebP: `/thumb/<пресет>/<путь в media>`
(`thumb` 240 px, `card` 640 px, `large` 1600 px). Их делает сервис `imgproxy` при первом запросе
(только эти пресеты, читает media только на чтение), nginx кеширует в `/var/cache/lekala-thumbs`
(заголовок `X-Cache-Status`). Оригиналы не меняются — на них ссылаются фиды и WB. Если imgproxy
недоступен, витрина сама переключается на оригиналы. Размеры — `IMGPROXY_PRESETS` в
`deploy/docker-compose.yml`; после смены размеров очистить кеш: `rm -rf /var/cache/lekala-thumbs/*`.
Локально (`nuxt dev`) прокси нет (`NUXT_PUBLIC_IMAGE_PROXY` пуст) — показываются оригиналы.

## Права

    /opt/lekala-data/{media,static,feeds,json}, logs/{backend,celery}   10001:10001
    /opt/lekala-data/logs/nuxt                                          1000:1000
    /opt/lekala-data/logs                                               root:root, 0711
    /opt/lekala-data/logs/nginx                                         root:www-data, 0750
    /var/backups/lekala                                                 root:root, 0750
    /etc/lekala                                                         root, 0750; файлы 0640, группа 10001

`logs` и `logs/nginx` должны быть проходимы для www-data: после ротации рабочие процессы nginx сами
открывают новый access.log. Без прав они молча пишут в удалённый файл (так было 21–22.12.2026).

Каталоги media — 0755, файлы — 0644: nginx (www-data) отдаёт их напрямую. Если файл в media появился
не из контейнера (руками от root) — `chown -R 10001:10001 /opt/lekala-data/media`.

## Перенос из /var/www/LECALAPPF (выполнен 2026-12-19)

До 2026-12-19 всё лежало в `/var/www/LECALAPPF`, данные — внутри `backend/`, код монтировался в контейнеры
с диска. Переезд: `/opt` и `/var/www` на одном диске, поэтому `mv` переименовывает, а не копирует
23 ГБ media; сайт и обмен стоят пару минут.

1. Подготовка (сайт работает): `git clone` в `/opt/lekala`; `/etc/lekala/backend.env` из
   `backend/lekala_ppf/.env`, `/etc/lekala/frontend.env` из `deploy/frontend.env`;
   `dc build backend frontend` из `/opt/lekala`.
2. Дождаться, когда celery ничего не выполняет (обмен с 1С — в :25 каждые 3 часа, фид Авито — в :16).
3. `docker compose -f /var/www/LECALAPPF/deploy/docker-compose.yml down`.
4. `mv` данных: `backend/media`, `backend/feed_for_marketplace` → `feeds`, `backend/json`, `logs/*` —
   в `/opt/lekala-data`; `backend/backup/*` — в `/var/backups/lekala`; `src/WBData`, `src/OzonData`,
   `logs/before-docker` — в `/opt/lekala-data/legacy`. Права — по разделу выше.
5. `cd /opt/lekala && ./deploy.sh --no-pull` (дамп, migrate, collectstatic, запуск, nginx, logrotate).
6. Старая папка `/var/www/LECALAPPF.old-20261219` (код, старый `.venv`, копии прежних конфигов nginx,
   logrotate и юнитов systemd) удалена 2026-12-19 после проверки. Юниты gunicorn/celery/celerybeat удалены.

Откатить сам переезд больше нельзя: копий прежних конфигов не осталось. Откат кода — `./deploy.sh --rollback`.
