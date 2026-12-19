# Прод lpff.ru в Docker

Раскладка как в jootoon: код отдельно, данные отдельно, секреты отдельно.

| Где | Что |
|-----|-----|
| `/opt/lekala` | рабочая копия git (`git@github.com:swa36/LECALAPPF.git`, ветка `master`) — только код |
| `/opt/lekala-data/media` | фото, видео, OG-картинки (≈23 ГБ) |
| `/opt/lekala-data/static` | результат `collectstatic` (в git его нет) |
| `/opt/lekala-data/feeds` | XML-фиды Авито и Али (в контейнере — `feed_for_marketplace/`) |
| `/opt/lekala-data/json` | выгрузки и отладочные ответы 1С/маркетплейсов |
| `/opt/lekala-data/logs/{backend,celery,nuxt,nginx}` | логи; в контейнере своя папка — `/app/logs` |
| `/opt/lekala-data/legacy` | архив: старые файлы `src/WBData`, `src/OzonData`, логи до Docker |
| `/var/cache/lekala-thumbs` | кеш nginx уменьшенных WebP фото (до 2 ГБ, можно удалить — соберётся заново) |
| `/var/backups/lekala` | дампы базы (`deploy.sh` снимает перед каждой выкладкой, хранит 10) |
| `/var/backups/lekala-daily` | ежедневный дамп в 03:15, хранение 14 дней, доступ только у root |
| `/etc/lekala/backend.env` | секреты Django (в контейнере — `lekala_ppf/.env`, только чтение) |
| `/etc/lekala/frontend.env` | переменные Nuxt (`NUXT_PUBLIC_SITE_URL` и др.) |

- Postgres 16, Redis, nginx, certbot — на сервере, не в контейнерах.
- Контейнеры (сеть хоста): `backend` (gunicorn, 127.0.0.1:8000), `celery` (очереди celery, catalog, images),
  `celerybeat` (ровно один!), `frontend` (Nuxt, 127.0.0.1:3000).
- Код запечён в образы, процессы работают не от root (бэкенд — UID 10001, витрина — UID 1000 `node`).
  Поправить код на сервере «на живую» нельзя: выкладка только через `./deploy.sh`.
- Данные подключаются в контейнеры по прежним путям внутри `/app`, поэтому код о раскладке не знает.
- Весь сайт закрыт паролем nginx (`/etc/nginx/lpff.htpasswd`): витрина, API, админка, static.
  Без пароля только то, что забирают маркетплейсы: фиды `/avito/`, `/ali/` и `/media/` — на фото
  ссылаются фиды (~70 тыс. ссылок `http://lpff.ru/media/…`), их же по адресу скачивает WB.
  Уведомления CloudPayments тоже за паролем: пока сайт закрыт, оплата не работает.
- Логи (как в newVDF): текущий день — в корне папки сервиса, прошлые — в подпапках `YYYY-MM-DD`,
  старше 30 дней удаляются. django.log и celery_*.log ротирует приложение (`lekala_ppf/log_handlers.py`),
  gunicorn, Nuxt и nginx — logrotate (`deploy/logrotate/lekala.conf`).

Короткая запись ниже: `dc` = `docker compose -f /opt/lekala/deploy/docker-compose.yml`.

## Контроль закрытой витрины

Юниты из `deploy/systemd` устанавливаются в `/etc/systemd/system` отдельно от deploy.sh.
После изменения файлов проверьте `systemd-analyze verify`, выполните `systemctl daemon-reload`,
затем `systemctl enable --now lekala-backup.timer lekala-watch.timer`.
Проверка каждые пять минут ожидает 401 на lpff.ru, работающие сервисы, минимум 2 ГиБ свободного
места, свежий ежедневный дамп и отсутствие оплат, ожидающих 1С более 15 минут.
Ошибки видны в `systemctl --failed` и `journalctl -u lekala-watch -u lekala-backup`.
Для внешнего оповещения подключите наблюдение за этими юнитами с другого хоста.
Дампы на хосте недоступны из контейнеров. Для восстановления после потери диска нужны
копии БД и media вне этого сервера.

До смены DNS команда `dc run --rm --no-deps backend python manage.py collect_bitrix`
обходит публичные страницы с паузой 20 секунд и сохраняет прогресс в
`/opt/lekala-data/json/bitrix-catalog.json`. Повторный запуск продолжает сбор.
Перенесите этот файл при переезде. Редиректы товаров требуют единственного совпадения
названия в видимом ассортименте. Несколько поколений одного товара ведут на выбор машины.
Неоднозначные названия разных товаров требуют ручной сверки. Проверьте долю 404 перед сменой DNS.

Гостевые ссылки на заказ и счёт действуют `PAYMENT_LINK_DAYS` дней (по умолчанию 7).
В админке в списке заказов доступно действие перевыпуска. Оно сразу отзывает старую ссылку.
HSTS и перенаправление HTTP на HTTPS выполняет nginx. Внутренние проверки и Nuxt используют
HTTP на loopback, поэтому W004 и W008 из `check --deploy` сверяются по внешнему HTTPS-ответу.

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
    /opt/lekala-data/logs/nginx                                         www-data
    /var/backups/lekala                                                 root:root, 0750
    /etc/lekala                                                         root, 0750; файлы 0640, группа 10001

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
