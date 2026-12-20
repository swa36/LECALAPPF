#!/usr/bin/env bash
# Выкладка lekalappf.ru (как deploy.sh в jootoon). Раскладка сервера — deploy/docker-compose.yml,
# подробности — docs/deploy/docker.md. Запуск из /opt/lekala от root.
set -Eeuo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

readonly REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly COMPOSE_FILE="$REPO_ROOT/deploy/docker-compose.yml"
readonly BACKEND_ENV="${BACKEND_ENV:-/etc/lekala/backend.env}"
readonly FRONTEND_ENV="${FRONTEND_ENV:-/etc/lekala/frontend.env}"
readonly BACKUP_DIR="${BACKUP_DIR:-/var/backups/lekala}"
readonly BACKUP_KEEP="${BACKUP_KEEP:-10}"
readonly DEPLOY_BRANCH="${DEPLOY_BRANCH:-master}"
readonly LAST_COMMIT_FILE="$REPO_ROOT/.last-successful-commit"
readonly PREVIOUS_COMMIT_FILE="$REPO_ROOT/.previous-successful-commit"
readonly NGINX_SITE_TARGET=/etc/nginx/sites-available/lekala
readonly NGINX_SITE_LINK=/etc/nginx/sites-enabled/lekala
readonly NGINX_ADMIN_SNIPPET=/etc/nginx/snippets/lekala-admin.conf
readonly LOGROTATE_TARGET=/etc/logrotate.d/lekala
readonly LOGROTATE_HELPER=/usr/local/sbin/lekala-logs-to-dated-dirs
readonly NUXT_ASSETS_DIR="${NUXT_ASSETS_DIR:-/opt/lekala-data/nuxt-assets}"
readonly NUXT_ASSETS_KEEP_DAYS="${NUXT_ASSETS_KEEP_DAYS:-180}"

DO_PULL=true
DO_PRUNE=true
DO_NGINX=true
DO_BACKUP=true
DO_MIGRATE=false
DO_BACKEND=false
DO_FRONTEND=false
DO_FULL=true
ROLLBACK_COMMIT=''

usage() {
    local exit_code="${1:-0}"
    printf '%bdeploy.sh%b — выкладка lekalappf.ru\n\n' "$GREEN" "$NC"
    printf 'Использование: ./deploy.sh [флаги]\n\n'
    printf '  -b, --backend       Пересобрать backend, celery и celerybeat\n'
    printf '  -f, --frontend      Пересобрать витрину (Nuxt)\n'
    printf '  -m, --migrate       Выполнить миграции (отдельно или вместе с -b)\n'
    printf '  --rollback <commit> Откатить код и контейнеры на commit (схему БД не трогает)\n'
    printf '  --no-pull           Не забирать изменения из origin/%s\n' "$DEPLOY_BRANCH"
    printf '  --no-prune          Не удалять старые образы\n'
    printf '  --no-nginx          Не обновлять конфигурацию nginx и logrotate\n'
    printf '  --no-backup         Без дампа БД (только если база недоступна)\n'
    printf '  -h, --help          Эта справка\n\n'
    printf 'Без флагов: дамп БД + pull + сборка всего + migrate + collectstatic\n'
    printf '+ запуск + проверки + nginx/logrotate. Дамп БД — перед любым режимом.\n\n'
    printf 'Примеры:\n'
    printf '  ./deploy.sh            # всё\n'
    printf '  ./deploy.sh -b         # только бэкенд\n'
    printf '  ./deploy.sh -b -m      # бэкенд с миграциями\n'
    printf '  ./deploy.sh -f         # только витрина\n'
    printf '  ./deploy.sh --rollback abc123\n'
    exit "$exit_code"
}

while [[ $# -gt 0 ]]; do
    case "$1" in
        -b|--backend) DO_BACKEND=true; DO_FULL=false; shift ;;
        -f|--frontend) DO_FRONTEND=true; DO_FULL=false; shift ;;
        -m|--migrate) DO_MIGRATE=true; DO_FULL=false; shift ;;
        --rollback)
            if [[ $# -lt 2 || -z "${2:-}" ]]; then
                printf '%bERROR: после --rollback нужен commit%b\n' "$RED" "$NC" >&2
                usage 1
            fi
            ROLLBACK_COMMIT="$2"; DO_PULL=false; DO_FULL=true; shift 2 ;;
        --no-pull) DO_PULL=false; shift ;;
        --no-prune) DO_PRUNE=false; shift ;;
        --no-nginx) DO_NGINX=false; shift ;;
        --no-backup) DO_BACKUP=false; shift ;;
        -h|--help) usage ;;
        *)
            printf '%bНеизвестный флаг: %s%b\n' "$RED" "$1" "$NC" >&2
            usage 1 ;;
    esac
done

cd "$REPO_ROOT"

if [[ "$(id -u)" -ne 0 ]]; then
    printf '%bERROR: запускать от root (дамп БД, nginx, logrotate)%b\n' "$RED" "$NC" >&2
    exit 1
fi

for command in git docker curl flock pg_dump; do
    if ! command -v "$command" >/dev/null 2>&1; then
        printf '%bERROR: не найдена команда %s%b\n' "$RED" "$command" "$NC" >&2
        exit 1
    fi
done

for env_file in "$BACKEND_ENV" "$FRONTEND_ENV"; do
    if [[ ! -f "$env_file" ]]; then
        printf '%bERROR: не найден %s (см. docs/deploy/docker.md)%b\n' "$RED" "$env_file" "$NC" >&2
        exit 1
    fi
done

# Неотслеживаемые файлы тоже стоп: сборка взяла бы их в образ, а git pull мог бы
# на них споткнуться. Данным в рабочей копии не место — они в /opt/lekala-data.
if ! git diff --quiet || ! git diff --cached --quiet \
    || [[ -n "$(git ls-files --others --exclude-standard)" ]]; then
    printf '%bERROR: в рабочей копии есть незакоммиченные изменения%b\n' "$RED" "$NC" >&2
    git status --short >&2
    exit 1
fi

exec 9>"$REPO_ROOT/.deploy.lock"
if ! flock -n 9; then
    printf '%bERROR: другой deploy.sh уже выполняется%b\n' "$RED" "$NC" >&2
    exit 1
fi

compose() {
    docker compose --project-name lekala --file "$COMPOSE_FILE" "$@"
}

wait_for_url() {
    local url="$1"
    for ((attempt = 1; attempt <= 45; attempt++)); do
        if curl --fail --silent --show-error --max-time 5 "$url" >/dev/null 2>&1; then
            return 0
        fi
        sleep 2
    done
    printf '%bНе отвечает: %s%b\n' "$RED" "$url" "$NC" >&2
    return 1
}

check_backend() { wait_for_url http://127.0.0.1:8000/api/v1/health/ready/; }
check_frontend() { wait_for_url http://127.0.0.1:3000/robots.txt; }
check_imgproxy() { wait_for_url http://127.0.0.1:8081/health; }

# База на сервере (не в контейнере), поэтому дамп снимает pg_dump сервера —
# той же версии, что и Postgres. Хранятся последние $BACKUP_KEEP дампов.
backup_database() {
    if [[ "$DO_BACKUP" != true ]]; then
        printf '%bДамп БД пропущен (--no-backup)%b\n' "$YELLOW" "$NC"
        return 0
    fi
    local db
    db="$(sed -n 's/^NAME_DB=//p' "$BACKEND_ENV" | tail -n 1 | tr -d '\r"'"'"' ')"
    if [[ -z "$db" ]]; then
        printf '%bERROR: NAME_DB не задан в %s%b\n' "$RED" "$BACKEND_ENV" "$NC" >&2
        return 1
    fi
    local target="$BACKUP_DIR/$db-$(date +%Y%m%d-%H%M%S).dump"
    printf '%b=== Дамп БД %s → %s ===%b\n' "$GREEN" "$db" "$target" "$NC"
    install -d -m 0750 "$BACKUP_DIR"
    if ! runuser -u postgres -- pg_dump -Fc "$db" >"$target.part"; then
        rm -f "$target.part"
        printf '%bERROR: дамп не снят, выкладка остановлена%b\n' "$RED" "$NC" >&2
        printf 'Если база недоступна и нужен аварийный откат — повторите с --no-backup.\n' >&2
        return 1
    fi
    mv "$target.part" "$target"
    chmod 0640 "$target"
    ls -1t "$BACKUP_DIR"/"$db"-*.dump | tail -n +"$((BACKUP_KEEP + 1))" | xargs -r rm -f
}

build_backend() {
    printf '%b=== Сборка backend ===%b\n' "$GREEN" "$NC"
    compose build --pull backend
    # Предупреждения тоже останавливают выкладку до миграций и перезапуска: работает прежняя версия.
    # W004/W008 (HSTS, редирект на HTTPS) выполняет nginx — они отключены в SILENCED_SYSTEM_CHECKS.
    compose run --rm --no-deps backend python manage.py check --deploy --fail-level WARNING
}

build_frontend() {
    printf '%b=== Сборка frontend ===%b\n' "$GREEN" "$NC"
    compose build --pull frontend
    archive_frontend_assets
}

# JS и CSS витрины (/_nuxt/) nginx отдаёт из архива всех сборок за NUXT_ASSETS_KEEP_DAYS дней.
# Имена файлов с хешем меняются при пересборке, а поисковые роботы и вкладки, открытые
# до выкладки, ещё долго запрашивают старые — без архива они получали бы 404.
# Копируем до перезапуска витрины: первая страница новой версии уже найдёт свои файлы.
archive_frontend_assets() {
    printf '%b=== Архив JS и CSS витрины ===%b\n' "$GREEN" "$NC"
    local container staging
    staging="$(mktemp -d)"
    container="$(docker create lekala-frontend)"
    if ! docker cp "$container:/app/.output/public/_nuxt/." "$staging/"; then
        docker rm "$container" >/dev/null
        rm -rf "$staging"
        printf '%bERROR: не удалось достать /_nuxt/ из образа витрины%b\n' "$RED" "$NC" >&2
        return 1
    fi
    docker rm "$container" >/dev/null
    install -d -m 0755 "$NUXT_ASSETS_DIR/_nuxt"
    # cp без -p ставит файлам текущее время, поэтому файлы этой сборки под чистку ниже не попадут.
    cp -r "$staging/." "$NUXT_ASSETS_DIR/_nuxt/"
    rm -rf "$staging"
    chmod -R u=rwX,go=rX "$NUXT_ASSETS_DIR"
    find "$NUXT_ASSETS_DIR/_nuxt" -type f -mtime +"$NUXT_ASSETS_KEEP_DAYS" -delete
    find "$NUXT_ASSETS_DIR/_nuxt" -mindepth 1 -type d -empty -delete
    printf 'В архиве: %s файлов, %s\n' "$(find "$NUXT_ASSETS_DIR/_nuxt" -type f | wc -l)" \
        "$(du -sh "$NUXT_ASSETS_DIR" | cut -f1)"
}

run_migrations() {
    printf '%b=== Миграции ===%b\n' "$GREEN" "$NC"
    compose run --rm --no-deps backend python manage.py migrate --noinput
}

collect_static() {
    printf '%b=== Collectstatic ===%b\n' "$GREEN" "$NC"
    compose run --rm --no-deps backend python manage.py collectstatic --noinput
}

# backend.env подключён файлом и читается при запуске процесса: Compose его изменений не видит,
# а образ из кеша может не поменяться. --force-recreate гарантирует, что выкладка применяет
# текущий backend.env. frontend.env подключён через env_file — его изменения Compose видит сам.
restart_backend() {
    # celery дорабатывает текущие задачи до 10 минут (stop_grace_period).
    printf '%b=== Перезапуск backend, celery, celerybeat ===%b\n' "$GREEN" "$NC"
    compose up --detach --no-deps --no-build --force-recreate backend celerybeat
    compose up --detach --no-deps --no-build --force-recreate celery
}

restart_frontend() {
    printf '%b=== Перезапуск frontend ===%b\n' "$GREEN" "$NC"
    compose up --detach --no-deps --no-build frontend
}

start_all() {
    printf '%b=== Запуск всех контейнеров ===%b\n' "$GREEN" "$NC"
    # Остановка Celery ждёт текущего обмена до 10 минут. Запускаем веб-сервисы
    # отдельной командой, иначе Compose держит их в состоянии Created всё это время.
    compose up --detach --no-build --force-recreate backend celerybeat
    compose up --detach --no-build frontend imgproxy
    compose up --detach --no-build --force-recreate --remove-orphans celery
}

# Сводка действующих настроек без секретов и сверка с работающим gunicorn (manage.py check_runtime).
# Расхождение — повод разобраться, а не откатывать код: печатаем предупреждение.
report_runtime_settings() {
    printf '%b=== Действующие настройки ===%b\n' "$GREEN" "$NC"
    if ! compose exec -T backend python manage.py check_runtime; then
        printf '%bВНИМАНИЕ: настройки не применены или небезопасны — см. выше%b\n' "$RED" "$NC" >&2
    fi
}

# Конфигурации nginx и logrotate живут в репозитории, применяются на сервере.
# nginx -t не прошёл — возвращается прежний файл, работающий nginx не меняется.
sync_host_configs() {
    if [[ "$DO_NGINX" != true ]]; then
        return 0
    fi

    install -m 0755 "$REPO_ROOT/deploy/logrotate/lekala-logs-to-dated-dirs" "$LOGROTATE_HELPER"
    install -m 0644 "$REPO_ROOT/deploy/logrotate/lekala.conf" "$LOGROTATE_TARGET"

    local site_source="$REPO_ROOT/deploy/nginx/lpff.ru.conf"
    # Правила админки: секретный адрес из backend.env (тот же ADMIN_URL_PATH читает Django).
    local admin_path admin_rendered
    admin_path="$(sed -n 's/^ADMIN_URL_PATH=//p' "$BACKEND_ENV" | tail -n 1 | tr -d "\"' \r" | sed 's#^/*##; s#/*$##')"
    admin_path="${admin_path:-admin}"
    if [[ ! "$admin_path" =~ ^[A-Za-z0-9][A-Za-z0-9_-]*$ ]]; then
        printf '%bERROR: ADMIN_URL_PATH в %s — только латиница, цифры, «-» и «_»%b\n' "$RED" "$BACKEND_ENV" "$NC" >&2
        return 1
    fi
    admin_rendered="$(mktemp)"
    sed "s#__ADMIN_URL_PATH__#$admin_path#g" "$REPO_ROOT/deploy/nginx/lekala-admin.conf.template" >"$admin_rendered"

    if cmp -s "$site_source" "$NGINX_SITE_TARGET" && cmp -s "$site_source" "$NGINX_SITE_LINK" \
        && cmp -s "$admin_rendered" "$NGINX_ADMIN_SNIPPET"; then
        rm -f "$admin_rendered"
        printf '%b=== nginx: конфигурация не менялась ===%b\n' "$GREEN" "$NC"
        return 0
    fi

    printf '%b=== Обновление конфигурации nginx ===%b\n' "$GREEN" "$NC"
    local saved saved_admin
    saved="$(mktemp)"
    saved_admin="$(mktemp)"
    [[ -f "$NGINX_SITE_TARGET" ]] && cp "$NGINX_SITE_TARGET" "$saved"
    [[ -f "$NGINX_ADMIN_SNIPPET" ]] && cp "$NGINX_ADMIN_SNIPPET" "$saved_admin"
    install -d -m 0755 "$(dirname "$NGINX_ADMIN_SNIPPET")"
    install -m 0640 -g www-data "$admin_rendered" "$NGINX_ADMIN_SNIPPET"
    rm -f "$admin_rendered"
    install -m 0644 "$site_source" "$NGINX_SITE_TARGET"
    ln -sfn "$NGINX_SITE_TARGET" "$NGINX_SITE_LINK"
    if ! nginx -t; then
        printf '%bERROR: nginx -t не прошёл, конфигурация возвращена%b\n' "$RED" "$NC" >&2
        [[ -s "$saved" ]] && install -m 0644 "$saved" "$NGINX_SITE_TARGET"
        if [[ -s "$saved_admin" ]]; then
            install -m 0640 -g www-data "$saved_admin" "$NGINX_ADMIN_SNIPPET"
        else
            rm -f "$NGINX_ADMIN_SNIPPET"
        fi
        rm -f "$saved" "$saved_admin"
        return 1
    fi
    rm -f "$saved" "$saved_admin"
    systemctl reload nginx
    printf '%b=== nginx перезагружен ===%b\n' "$GREEN" "$NC"
}

rebuild_commit() {
    local commit="$1"
    printf '%b=== Пересборка commit %s (схема БД не откатывается) ===%b\n' "$YELLOW" "$commit" "$NC"
    git checkout --quiet --detach "$commit"
    build_backend
    build_frontend
    collect_static
    start_all
    sync_host_configs
    check_backend && check_frontend
}

before_commit="$(git rev-parse HEAD)"

printf '%b=== Выкладка lekalappf.ru ===%b\n' "$GREEN" "$NC"
printf 'Сейчас: %s (%s)\n' "$(git rev-parse --short HEAD)" "$(git log -1 --format='%s')"

backup_database

if [[ -n "$ROLLBACK_COMMIT" ]]; then
    git fetch --quiet --prune origin "$DEPLOY_BRANCH"
    rollback_sha="$(git rev-parse --verify "$ROLLBACK_COMMIT^{commit}")"
    rebuild_commit "$rollback_sha"
    printf '%s\n' "$before_commit" >"$PREVIOUS_COMMIT_FILE"
    printf '%s\n' "$rollback_sha" >"$LAST_COMMIT_FILE"
    printf '%b=== Откат завершён. Вернуться: git switch %s && ./deploy.sh ===%b\n' "$GREEN" "$DEPLOY_BRANCH" "$NC"
    compose ps
    exit 0
fi

if [[ "$DO_PULL" == true ]] && [[ "$DO_FULL" == true || "$DO_BACKEND" == true || "$DO_FRONTEND" == true ]]; then
    printf '%b=== git pull --ff-only origin/%s ===%b\n' "$GREEN" "$DEPLOY_BRANCH" "$NC"
    git switch --quiet "$DEPLOY_BRANCH"
    git pull --ff-only origin "$DEPLOY_BRANCH"
fi

deployed_commit="$(git rev-parse HEAD)"
printf 'Выкладываем: %s (%s)\n' "$(git rev-parse --short HEAD)" "$(git log -1 --format='%s')"

if [[ "$DO_MIGRATE" == true && "$DO_BACKEND" == false && "$DO_FRONTEND" == false && "$DO_FULL" == false ]]; then
    run_migrations
    printf '%b=== Миграции выполнены ===%b\n' "$GREEN" "$NC"
    exit 0
fi

if [[ "$DO_FULL" == true ]]; then
    build_backend
    build_frontend
    run_migrations
    collect_static
    start_all
else
    if [[ "$DO_BACKEND" == true ]]; then
        build_backend
        [[ "$DO_MIGRATE" == true ]] && run_migrations
        collect_static
        restart_backend
    fi
    if [[ "$DO_FRONTEND" == true ]]; then
        build_frontend
        restart_frontend
    fi
fi

health_ok=true
if [[ "$DO_FULL" == true || "$DO_BACKEND" == true ]]; then
    check_backend || health_ok=false
fi
if [[ "$DO_FULL" == true || "$DO_FRONTEND" == true ]]; then
    check_frontend || health_ok=false
fi
# Уменьшенные фото не повод откатывать выкладку: без imgproxy витрина покажет иконки вместо фото.
if [[ "$DO_FULL" == true ]] && ! check_imgproxy; then
    printf '%bВНИМАНИЕ: imgproxy не отвечает — фото на витрине не покажутся (dc logs imgproxy)%b\n' "$RED" "$NC" >&2
fi

if [[ "$health_ok" != true ]]; then
    printf '%bERROR: новая версия не отвечает%b\n' "$RED" "$NC" >&2
    compose ps >&2 || true
    compose logs --tail 100 backend frontend >&2 || true
    if [[ "$before_commit" != "$deployed_commit" ]]; then
        rebuild_commit "$before_commit" || true
        git switch --quiet "$DEPLOY_BRANCH" || true
    fi
    printf '%bСхема БД автоматически не откатывалась. Дамп — в %s.%b\n' "$YELLOW" "$BACKUP_DIR" "$NC" >&2
    exit 1
fi

if [[ "$DO_FULL" == true || "$DO_BACKEND" == true ]]; then
    report_runtime_settings
fi

# Проверки идут напрямую в 127.0.0.1, минуя nginx, поэтому его конфигурация —
# после них: сначала убеждаемся, что сервисы живы.
sync_host_configs

if [[ "$before_commit" != "$deployed_commit" ]]; then
    printf '%s\n' "$before_commit" >"$PREVIOUS_COMMIT_FILE"
fi
printf '%s\n' "$deployed_commit" >"$LAST_COMMIT_FILE"

if [[ "$DO_PRUNE" == true ]]; then
    printf '%b=== Удаление старых образов ===%b\n' "$GREEN" "$NC"
    docker image prune --force
    docker builder prune --force --filter until=24h >/dev/null || true
fi

printf '%b=== Готово: %s ===%b\n' "$GREEN" "$(git rev-parse --short HEAD)" "$NC"
compose ps
