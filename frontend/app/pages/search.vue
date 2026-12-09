<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { searchQueryFromRoute, searchRouteQuery } from '~/utils/searchQuery'

// Новый запрос получает собственные данные. Смена страницы обновляет текущую выдачу.
definePageMeta({ key: route => searchQueryFromRoute(route.query).q })

const route = useRoute()
const router = useRouter()
const q = searchQueryFromRoute(route.query).q
const pageNumber = computed(() => searchQueryFromRoute(route.query).page)
const title = q ? `Результаты поиска: «${q}»` : 'Поиск'
const searchStart = useTemplateRef<HTMLElement>('searchStart')

async function setPage(page: number) {
  const failure = await router.push({ path: '/search/', query: searchRouteQuery(q, page) })
  if (failure) return

  searchStart.value?.focus({ preventScroll: true })
  searchStart.value?.scrollIntoView()
}

const listing = q
  ? await useApiPage<components['schemas']['SearchResults']>(
      `search:${q}`,
      '/api/v1/search/',
      () => searchRouteQuery(q, pageNumber.value),
    )
  : undefined

useSeoMeta({ title, robots: 'noindex, follow' })
</script>

<template>
  <section ref="searchStart" aria-labelledby="search-title" tabindex="-1" class="search-results">
    <h1 id="search-title" class="text-h5 font-weight-bold text-break mb-4">{{ title }}</h1>
    <p v-if="!q" class="text-muted">Введите марку, модель или артикул</p>

    <template v-else-if="listing">
      <nav v-if="listing.vehicles.length" aria-label="Найденные марки и модели" class="d-flex flex-wrap ga-2 mb-4">
        <v-chip
          v-for="vehicle in listing.vehicles"
          :key="vehicle.path"
          :to="vehicle.path"
          variant="tonal"
          color="primary-darken"
        >
          {{ vehicle.kind === 'make' ? 'Марка' : 'Модель' }}: {{ vehicle.title }}
        </v-chip>
      </nav>

      <ProductResults :listing="listing" @update:page="setPage">
        <template v-if="!listing.vehicles.length" #empty>
          <p>Ничего не нашлось</p>
          <NuxtLink to="/cars/">Подбор по авто</NuxtLink>
        </template>
      </ProductResults>
    </template>
  </section>
</template>

<style scoped>
.search-results {
  scroll-margin-top: calc(var(--app-header-height, 114px) + 12px);
}
</style>
