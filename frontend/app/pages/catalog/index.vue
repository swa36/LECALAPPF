<script setup lang="ts">
import { useCategoriesRoots } from '~/composables/useCategoriesRoots'
import { toPageError } from '~/utils/apiError'
import { formatCount } from '~/utils/format'
import { absoluteSiteUrl } from '~/utils/seo'

const catalog = { name: 'Каталог', path: '/catalog/' }
const description = 'Каталог готовых лекал PPF для автомобилей, мотоциклов и экранов.'
const { public: { siteUrl } } = useRuntimeConfig()
const canonical = absoluteSiteUrl(catalog.path, siteUrl)

useSeoMeta({ title: catalog.name, description, ogTitle: catalog.name, ogDescription: description, ogUrl: canonical })
useHead({ link: [{ rel: 'canonical', href: canonical }] })

const { data: categories, error, execute } = useCategoriesRoots()
if (!categories.value && (!import.meta.server || !error.value)) await execute()
if (error.value) {
  const { statusCode, message } = toPageError(error.value)
  throw createError({ statusCode, message, fatal: true })
}

const tiles = computed(() => categories.value?.map(category => ({
  title: category.name,
  subtitle: formatCount(category.count, { one: 'товар', few: 'товара', many: 'товаров' }),
  path: category.path,
  image: null,
})) ?? [])
</script>

<template>
  <div>
    <Breadcrumbs :items="[catalog]" />
    <h1 class="text-h5 font-weight-bold mt-3 mb-4">{{ catalog.name }}</h1>
    <TileGrid v-if="tiles.length" :items="tiles" fallback-icon="mdi-layers-outline" />
    <p v-else class="text-muted">Категорий пока нет</p>
  </div>
</template>
