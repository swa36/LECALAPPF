<script setup lang="ts">
import type { components } from '~/types/api'

/** Кнопки входа через внешние сервисы. Список даёт сервер: без ключей в backend.env блока нет. */
const props = defineProps<{
  /** Куда вернуть покупателя после входа. */
  next: string
  /** Кнопки стоят над формой: «или» рисуем под ними. */
  above?: boolean
}>()

const api = useStorefrontApi()
const { data: providers } = useLazyAsyncData(
  'social-providers',
  // Сбой списка не мешает войти по паролю.
  () => api.get<components['schemas']['SocialProvider'][]>('/api/v1/account/oauth/providers/').catch(() => []),
  { default: () => [] },
)

function startUrl(id: string) {
  return `/api/v1/account/oauth/${id}/start/?${new URLSearchParams({ next: props.next })}`
}
</script>

<template>
  <div v-if="providers.length" class="social-login" :class="{ 'social-login--above': above }">
    <div class="social-login-or">или</div>
    <v-btn
      v-for="provider in providers" :key="provider.id" :href="startUrl(provider.id)" rel="nofollow"
      variant="outlined" size="large" block class="social-login-button"
    >
      <template #prepend>
        <span v-if="provider.id === 'yandex'" class="social-login-yandex" aria-hidden="true">Я</span>
        <svg v-else-if="provider.id === 'vk'" viewBox="2 2 20 20" width="24" height="24" aria-hidden="true">
          <path fill="#0077FF" d="M15.07 2H8.93C3.33 2 2 3.33 2 8.93v6.14C2 20.67 3.33 22 8.93 22h6.14C20.67 22 22 20.67 22 15.07V8.93C22 3.33 20.67 2 15.07 2zm2.19 13.27h-1.56c-.59 0-.77-.47-1.83-1.55-.92-.91-1.32-.91-1.55-.91-.32 0-.41.09-.41.53v1.41c0 .38-.12.6-1.11.6-1.64 0-3.45-1-4.72-2.86C4.94 10.3 4.5 8.5 4.5 8.12c0-.23.09-.44.53-.44h1.56c.4 0 .55.18.7.6.77 2.24 2.06 4.2 2.59 4.2.2 0 .29-.09.29-.59V9.72c-.06-1.05-.61-1.14-.61-1.52 0-.18.15-.37.38-.37h2.46c.32 0 .44.17.44.55v2.96c0 .32.15.44.23.44.2 0 .38-.12.76-.5 1.17-1.32 2-3.35 2-3.35.11-.23.32-.44.73-.44h1.56c.47 0 .57.24.47.56-.2.88-2.1 3.6-2.1 3.6-.17.27-.23.38 0 .67.17.21.73.73 1.11 1.17.68.79 1.2 1.46 1.34 1.91.14.47-.09.7-.56.7z"/>
        </svg>
      </template>
      Войти с {{ provider.name }}
    </v-btn>
  </div>
</template>

<style scoped>
.social-login {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 16px;
}

.social-login--above {
  margin: 0 0 20px;
}

.social-login--above .social-login-or {
  order: 1;
}

.social-login-or {
  display: flex;
  align-items: center;
  gap: 12px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.social-login-or::before,
.social-login-or::after {
  flex: 1;
  height: 1px;
  background: rgba(var(--v-border-color), var(--v-border-opacity));
  content: '';
}

.social-login-button {
  letter-spacing: normal;
  text-transform: none;
}

.social-login-yandex {
  display: grid;
  place-items: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #fc3f1d;
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  line-height: 1;
}
</style>
