<script setup lang="ts">
import type { components } from '~/types/api'
import { toPageError } from '~/utils/apiError'
import { formatCount } from '~/utils/format'
import {
  listApiParams,
  listQueryFromRoute,
  routeQueryFor,
  type ListBase,
  type ListQuery,
} from '~/utils/listQuery'

const props = defineProps<{ base: ListBase; title?: string }>()
const route = useRoute()
const router = useRouter()
const api = useStorefrontApi()
const listStart = useTemplateRef<HTMLElement>('listStart')
const query = computed(() => listQueryFromRoute(route.query))
const params = computed(() => listApiParams(props.base, query.value))
const key = computed(() => 'products:' + JSON.stringify(params.value))

const request = useAsyncData(
  key,
  () => api.get<components['schemas']['ProductList']>('/api/v1/products/', params.value),
  { watch: [() => route.query] },
)
const { data: listing, error, status } = request

function listingError(reason: unknown) {
  const { statusCode, message } = toPageError(reason)
  return createError({ statusCode, message, fatal: true })
}

let initialLoadDone = false
if (import.meta.client) {
  watch(error, (reason) => {
    if (initialLoadDone && reason) showError(listingError(reason))
  })
}

const zone = computed(() => query.value.zone)
const zones = computed(() => listing.value?.facets.zones ?? [])
const hasZoneFilter = computed(() => zones.value.length > 0 || zone.value !== undefined)
const productCount = computed(() => formatCount(listing.value?.count ?? 0, {
  one: 'товар', few: 'товара', many: 'товаров',
}))

function pushQuery(next: ListQuery) {
  return router.push({ path: route.path, query: routeQueryFor(next) })
}

function setZone(zone: string | undefined) {
  return pushQuery({ ...query.value, zone, page: 1 })
}

function setOrdering(ordering: ListQuery['ordering']) {
  return pushQuery({ ...query.value, ordering, page: 1 })
}

async function setPage(page: number) {
  const failure = await pushQuery({ ...query.value, page })
  if (failure) return

  listStart.value?.focus({ preventScroll: true })
  listStart.value?.scrollIntoView()
}

await request
initialLoadDone = true
if (error.value) throw listingError(error.value)
</script>

<template>
  <section
    ref="listStart"
    class="product-list"
    :aria-label="title ?? 'Список товаров'"
    tabindex="-1"
  >
    <h2 v-if="title" class="text-h6 font-weight-bold mb-3">{{ title }}</h2>
    <div class="list-layout" :class="{ 'with-zones': hasZoneFilter }">
      <div v-if="hasZoneFilter" class="list-filters">
        <ZoneChips :zones="zones" :model-value="zone" @update:model-value="setZone" />
      </div>
      <div class="list-content" :aria-busy="status === 'pending'">
        <div class="list-toolbar">
          <SortSelect
            :model-value="query.ordering"
            class="list-sort"
            @update:model-value="setOrdering"
          />
          <p v-if="listing" class="list-count" aria-live="polite">{{ productCount }}</p>
        </div>
        <div class="list-progress">
          <v-progress-linear
            v-if="status === 'pending'"
            color="primary"
            aria-label="Загрузка товаров"
            indeterminate
          />
        </div>
        <template v-if="listing">
          <ul v-if="listing.results.length" class="product-grid">
            <li v-for="card in listing.results" :key="card.path">
              <ProductCard :card="card" />
            </li>
          </ul>
          <div v-else class="list-empty">
            <p>Товаров пока нет</p>
            <NuxtLink to="/cars/">Подбор по авто</NuxtLink>
          </div>
          <v-pagination
            v-if="listing.pages > 1"
            :model-value="listing.page"
            :length="listing.pages"
            :total-visible="5"
            class="list-pagination mt-4"
            density="comfortable"
            size="small"
            rounded="lg"
            active-color="primary"
            @update:model-value="setPage"
          />
        </template>
      </div>
    </div>
  </section>
</template>

<style scoped>
.product-list {
  margin-top: 28px;
  scroll-margin-top: calc(var(--app-header-height, 114px) + 12px);
}

.list-layout {
  display: grid;
  align-items: start;
  gap: 20px;
}

.list-filters,
.list-empty {
  padding: 16px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.list-content {
  min-width: 0;
}

.list-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px 16px;
}

.list-sort {
  flex: 0 1 190px;
  min-width: 160px;
}

.list-count {
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.list-progress {
  height: 4px;
  margin: 4px 0 6px;
}

.product-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  padding: 0;
  list-style: none;
}

.list-empty a {
  display: inline-block;
  margin-top: 4px;
  color: rgb(var(--v-theme-primary-darken));
}

.list-pagination :deep(.v-pagination__list) {
  flex-wrap: wrap;
}

@media (min-width: 960px) {
  .with-zones {
    grid-template-columns: 220px minmax(0, 1fr);
  }

  .with-zones .product-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 959px) {
  .product-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 660px) {
  .list-layout {
    gap: 14px;
  }

  .product-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}

@media (max-width: 350px) {
  .product-grid {
    grid-template-columns: 1fr;
  }
}
</style>
