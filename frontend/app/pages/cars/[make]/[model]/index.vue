<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { formatCount } from '~/utils/format'
import { slugSegment } from '~/utils/routeSlug'

const { params } = useRoute()
const make = slugSegment(params.make)
const model = slugSegment(params.model)
const apiPath = '/api/v1/cars/' + [make, model].join('/') + '/'
const page = await useApiPage<components['schemas']['CarModelDetail']>(apiPath, apiPath, { paginated: true })

const makeCrumb = computed(() => page.value?.breadcrumbs[0])
const crumbs = computed(() => [
  { name: 'Подбор по авто', path: '/cars/' },
  ...(page.value?.breadcrumbs ?? []),
])

const { public: { siteUrl } } = useRuntimeConfig()
useHead(() => ({
  script: page.value ? jsonLdScripts([breadcrumbJsonLd(crumbs.value, siteUrl)]) : [],
}))
const tiles = computed(() => page.value?.generations.map(generation => {
  const { title, years, count, path, image } = generation
  const yearSuffix = ' ' + years
  const name = years && title.endsWith(yearSuffix) ? title.slice(0, -yearSuffix.length) : title
  const productCount = formatCount(count, { one: 'товар', few: 'товара', many: 'товаров' })

  return { title: name, subtitle: [years, productCount].filter(Boolean).join(' · '), path, image }
}) ?? [])
</script>

<template>
  <div v-if="page">
    <Breadcrumbs :items="crumbs" />
    <h1 class="text-h5 font-weight-bold mt-3 mb-2">Лекала PPF для {{ makeCrumb?.name }} {{ page.name }}</h1>
    <p class="text-muted">Выберите поколение по годам выпуска</p>

    <nav aria-label="Шаги подбора автомобиля" class="d-flex flex-wrap ga-2 my-4">
      <v-chip
        to="/cars/"
        color="primary"
        variant="tonal"
        :aria-label="'Выбрать другую марку. Текущая марка — ' + (makeCrumb?.name ?? '')"
      >
        1. Марка: {{ makeCrumb?.name }} <span class="ms-1" aria-hidden="true">✕</span>
      </v-chip>
      <v-chip
        :to="makeCrumb?.path"
        color="primary"
        variant="tonal"
        :aria-label="'Выбрать другую модель. Текущая модель — ' + page.name"
      >
        2. Модель: {{ page.name }} <span class="ms-1" aria-hidden="true">✕</span>
      </v-chip>
      <v-chip color="primary" variant="flat" aria-current="step">3. Поколение</v-chip>
    </nav>
    <TileGrid :items="tiles" />
    <ProductList :base="{ make, model }" title="Товары для модели" />
  </div>
</template>
