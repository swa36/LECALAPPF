# Вход через Яндекс ID: план

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** вход и регистрация через Яндекс ID с заделом под VK ID.

**Architecture:** `shop/oauth.py` — провайдеры (адрес авторизации, обмен кода, профиль); `shop/social.py` — API
и правила магазина. Незавершённый вход лежит в сессии Django. Витрина: компонент с кнопками и страница `/login/social/`.

**Tech Stack:** Django 5.2, DRF, requests; Nuxt 4, Vuetify 3. Новых зависимостей нет.

**Spec:** `docs/superpowers/specs/2026-12-23-social-login-design.md`

## Global Constraints

- Ключи: `YANDEX_ID_CLIENT_ID`, `YANDEX_ID_CLIENT_SECRET`; пустые — кнопки нет.
- Адрес возврата: `{SITE_URL}/api/v1/account/oauth/yandex/callback/`.
- Токены сервиса не хранить и не писать в журнал.

## Review Focus

- Повторное открытие адреса возврата (кнопка «Назад») — сообщение на `/login/`, не ошибка 500.
- Яндекс недоступен или ответил не JSON — то же сообщение.
- Почта занята между показом формы и отправкой — страница переключается на ввод пароля.
- Телефон не РФ/КЗ/РБ — кабинет создаётся с пустым телефоном.
- Кабинет отключён (`is_active=False`) — вход не выполняется.

### Task 1: модель и провайдер

**Files:** Modify `backend/shop/models.py`, `admin.py`, `lekala_ppf/settings.py`, `.env.example`;
Create `backend/shop/oauth.py`, `backend/shop/migrations/0012_social_account.py`; Test `backend/shop/tests/test_social.py`

**Produces:** `SocialAccount(user, provider, uid, created_at)`, уникальность `(provider, uid)`;
`oauth.enabled_providers() -> dict[str, Provider]`; `Provider.authorize_url(redirect_uri, state, challenge) -> str`;
`Provider.fetch_profile(params, redirect_uri, verifier) -> Profile(uid, email, first_name, last_name, phone)`; `OAuthError`.

- [ ] Тесты: адрес авторизации содержит `state`, `code_challenge_method=S256`; сбой сети и не-JSON дают `OAuthError`.
- [ ] Реализация, миграция, тесты проходят.

### Task 2: API входа

**Files:** Create `backend/shop/social.py`; Modify `urls.py`, `accounts.py`, письмо `welcome.*`; Test тот же.

**Produces** (все под `/api/v1/account/oauth/`): `GET providers/`; `GET <provider>/start/?next=`;
`GET <provider>/callback/`; `GET pending/` → `{provider, provider_name, mode, email, first_name, last_name, phone, next}`,
`mode` ∈ `register|link|email|code`; `POST email/ {email}`; `POST complete/ {personal_data_consent, code?}`;
`POST link/ {password}`. Поле `has_password` в `Me`.

- [ ] Тесты на каждое правило спецификации и каждую строку Review Focus.
- [ ] Реализация, весь набор `shop` проходит.

### Task 3: витрина

**Files:** Create `frontend/app/components/SocialLogin.vue`, `app/pages/login/social.vue`; Move `pages/login.vue` → `pages/login/index.vue`;
Modify `register.vue`, `checkout/LoginDialog.vue`, `account/index.vue`, `useAuth.ts`, схема и типы API; Test `frontend/tests/authForm.test.ts`

- [ ] Тест `socialLoginError(code)`; typecheck, тесты, сборка проходят.

### Task 4: проверка

- [ ] Секрет принят Яндексом (обмен заведомо неверного кода даёт `invalid_grant`, а не `invalid_client`).
- [ ] Страницы открываются в браузере; живой вход выполняет владелец.
