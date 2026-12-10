<script setup lang="ts">
import type { NuxtError } from '#app'
import { pageErrorTitles } from '~/utils/apiError'
import { buildErrorPageHead } from '~/utils/errorHead'

// Снимок меты — обычные объекты; unhead ждёт узкие литеральные типы тегов.
type HeadObject = Extract<Parameters<typeof useHead>[0], { meta?: unknown }>

const props = defineProps<{ error: NuxtError }>()
const statusCode = computed(() => props.error.statusCode || 500)

const errorCopy: Record<number, { title: string, description: string }> = {
  404: {
    title: pageErrorTitles[404],
    description: 'Проверьте адрес или найдите нужные лекала в подборе по автомобилю.',
  },
  410: {
    title: pageErrorTitles[410],
    description: 'В подборе по автомобилю можно посмотреть другие комплекты.',
  },
  503: {
    title: pageErrorTitles[503],
    description: 'Попробуйте обновить страницу через несколько минут.',
  },
}
const copy = computed(() => errorCopy[statusCode.value] ?? {
  title: 'Не удалось открыть страницу',
  description: 'Попробуйте обновить страницу или вернуться на главную.',
})

useHead(() => buildErrorPageHead({
  isServer: import.meta.server,
  gone: [404, 410].includes(statusCode.value),
  title: copy.value.title,
}) as HeadObject)
</script>

<template>
  <NuxtLayout name="default">
    <section class="error-main">
      <div class="error-card">
        <p class="error-code">{{ statusCode }}</p>
        <h1 class="error-title">{{ copy.title }}</h1>
        <p class="error-description">{{ copy.description }}</p>
        <div class="error-actions">
          <v-btn
            href="/"
            color="primary"
            rounded="lg"
            height="44"
            class="text-none font-weight-bold"
            flat
            @click.prevent="clearError({ redirect: '/' })"
          >
            На главную
          </v-btn>
          <v-btn
            href="/cars/"
            variant="outlined"
            color="primary-darken"
            rounded="lg"
            height="44"
            class="text-none font-weight-bold"
            @click.prevent="clearError({ redirect: '/cars/' })"
          >
            Подбор по авто
          </v-btn>
        </div>
      </div>
    </section>
  </NuxtLayout>
</template>

<style scoped>
.error-main {
  display: grid;
  place-items: center;
  padding: 24px 12px;
}

.error-card {
  width: min(100%, 520px);
  padding: clamp(24px, 7vw, 48px) clamp(16px, 5vw, 32px);
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  text-align: center;
}

.error-code {
  margin: 0 0 16px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: clamp(4rem, 13vw, 6rem);
  font-weight: 800;
  line-height: 1;
}

.error-title {
  margin: 0 0 12px;
  font-size: clamp(1.25rem, 4vw, 1.5rem);
  line-height: 1.3;
}

.error-description {
  margin: 0;
  color: rgb(var(--v-theme-muted));
  font-size: 0.9375rem;
  line-height: 1.5;
}

.error-actions {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  margin-top: 24px;
}
</style>
