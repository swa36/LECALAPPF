# План: раздел «Статьи»

Спека: `docs/superpowers/specs/2026-12-24-articles-section-design.md`. Ветка `feature/articles`.
Выполнен 24.12.2026, на прод не выложен. Каждый шаг бэкенда — вместе с тестами в `backend/blog/tests/`.

1. **Каркас `blog`**: `models.py`, `access.py`, `apps.py`, `admin.py`, `INSTALLED_APPS`; миграции `0001_initial`,
   `0002_editor_role`, `0003_cleanup_schedule`.
2. **Содержимое**: `sanitize.py` (nh3), `blocks.py`; `storefront/video.py` — адреса `video_ext.php` и `youtube-nocookie.com`.
3. **Фото и публикация**: `images.py`, `tasks.py`, `publishing.py`.
4. **Подбор**: `brands.py` (марка по разделу, виды лекал), `matching.py` (`articles_for_product`, `related_articles`,
   `coverage`), `labels.py`, `search.py`.
5. **API**: `payloads.py`, `serializers.py`, `views.py`, `editor_views.py`, `urls.py`; `can_edit_articles` в `me`;
   статьи в `sitemap`.
6. **Схема**: `pnpm schema`, `pnpm types`; тест схемы без предупреждений.
7. **Витрина, чтение**: `utils/blog.ts`, `useBlogState.ts`, `useInfoMenu.ts`, `components/blog/*`, `pages/blog/index.vue`, `[slug].vue`;
   блок в `ProductDetail`, плитка на главной, меню и подвал, sitemap и robots.
8. **Редактор**: Editor.js 2.31.7, header 2.8.9, list 2.0.9; `app/editor/*`, `components/blog/editor/*`, `pages/blog/editor/*`.
9. **Копия фото**: `deploy/systemd/lekala-backup.service`, `docs/deploy/docker.md`.
10. **Проверка**: тесты и сборка; браузер на копии базы: обе темы, 375 и 1280 px, `NUXT_CSP_MODE=enforce`,
    роли (гость, покупатель, оптовик, редактор), публикация и снятие.

Выкладка (по команде владельца): `./deploy.sh -b -m`, затем `./deploy.sh -f`; юнит копии ставится отдельно.
