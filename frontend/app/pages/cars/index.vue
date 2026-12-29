<script setup lang="ts">
import type { components } from '~/types/api'
import { usePageSeo } from '~/composables/usePageSeo'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { pageSeo } from '~/utils/seo'

const title = 'Подбор лекал по марке автомобиля'
const query = ref<string | null>('')
const makes = await useApiPage<components['schemas']['MakeList'][]>('cars', '/api/v1/cars/')

const filteredMakes = computed(() => {
  const term = query.value?.trim().toLocaleLowerCase('ru-RU') ?? ''
  return makes.value?.filter(make => make.name.toLocaleLowerCase('ru-RU').includes(term)) ?? []
})

const description = 'Готовые лекала PPF под вашу машину: выберите марку, модель и поколение.'
const { public: { siteUrl } } = useRuntimeConfig()
usePageSeo(() => pageSeo({ title, description, canonical: '/cars/' }, siteUrl))
useHead({ script: jsonLdScripts([breadcrumbJsonLd([{ name: 'Подбор по авто', path: '/cars/' }], siteUrl)]) })
</script>

<template>
  <div v-if="makes" class="cars-page">
    <Breadcrumbs :items="[{ name: 'Подбор по авто', path: null }]" />
    <h1>{{ title }}</h1>

    <div class="cars-panel">
      <v-text-field
        v-model="query"
        class="make-filter"
        label="Фильтр по названию марки"
        prepend-inner-icon="mdi-magnify"
        variant="outlined"
        density="comfortable"
        color="primary"
        hide-details
        clearable
        autocomplete="off"
      />
      <MakeTiles v-if="filteredMakes.length" :makes="filteredMakes" />
      <p v-else class="cars-empty" role="status">
        {{ makes.length ? 'По этому запросу марки не найдены.' : 'Марки пока не добавлены.' }}
      </p>
    </div>
  </div>
</template>

<style scoped>
.cars-page h1 {
  margin: 12px 0 20px;
  font-size: clamp(1.5rem, 4vw, 1.75rem);
  font-weight: 700;
  line-height: 1.25;
}

.cars-panel {
  padding: clamp(14px, 2vw, 22px);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.make-filter {
  max-width: 420px;
  margin-bottom: 18px;
}

.cars-empty {
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}
</style>
