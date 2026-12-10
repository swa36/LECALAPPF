<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { formatCount } from '~/utils/format'
import { slugSegment } from '~/utils/routeSlug'

const make = slugSegment(useRoute().params.make)
const apiPath = '/api/v1/cars/' + make + '/'
const page = await useApiPage<components['schemas']['MakeDetail']>(apiPath, apiPath, { paginated: true })

const crumbs = computed(() => [
  { name: 'Подбор по авто', path: '/cars/' },
  ...(page.value?.breadcrumbs ?? []),
])

const { public: { siteUrl } } = useRuntimeConfig()
useHead(() => ({
  script: page.value ? jsonLdScripts([breadcrumbJsonLd(crumbs.value, siteUrl)]) : [],
}))
const tiles = computed(() => page.value?.models.map(model => ({
  title: model.name,
  subtitle: formatCount(model.count, { one: 'товар', few: 'товара', many: 'товаров' }),
  path: model.path,
  image: model.image,
})) ?? [])
</script>

<template>
  <div v-if="page">
    <Breadcrumbs :items="crumbs" />
    <h1 class="text-h5 font-weight-bold mt-3 mb-2">Лекала PPF для {{ page.name }}</h1>
    <p class="text-muted">Выберите модель</p>

    <nav aria-label="Шаги подбора автомобиля" class="d-flex flex-wrap ga-2 my-4">
      <v-chip
        to="/cars/"
        color="primary"
        variant="tonal"
        :aria-label="'Выбрать другую марку. Текущая марка — ' + page.name"
      >
        1. Марка: {{ page.name }} <span class="ms-1" aria-hidden="true">✕</span>
      </v-chip>
      <v-chip color="primary" variant="flat" aria-current="step">2. Модель</v-chip>
      <v-chip>3. Поколение</v-chip>
    </nav>
    <TileGrid :items="tiles" />
    <ProductList :base="{ make }" title="Товары для марки" />
  </div>
</template>
