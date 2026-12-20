<script setup lang="ts">
import { useDisplay } from 'vuetify'
import { useCategoriesRoots } from '~/composables/useCategoriesRoots'
import type { components } from '~/types/api'
import { filterMakes, selectCatalogMake } from '~/utils/catalogMenu'
import { formatCount } from '~/utils/format'

type Make = components['schemas']['MakeList']
type MakeDetail = components['schemas']['MakeDetail']
type SearchResults = components['schemas']['SearchResults']
type ModelRequest =
  | { status: 'pending' | 'error' }
  | { status: 'success', models: MakeDetail['models'] }

defineProps<{ pages: components['schemas']['PageMenu'][] }>()
const open = defineModel<boolean>({ required: true })

const api = useStorefrontApi()
const { width } = useDisplay()
const mobile = computed(() => width.value < 600)
const {
  data: makes,
  status: makesStatus,
  execute: fetchMakes,
} = useAsyncData('cars-makes', () => api.get<Make[]>('/api/v1/cars/'), {
  immediate: false,
  dedupe: 'defer',
})
const {
  data: categories,
  status: categoriesStatus,
  execute: fetchCategories,
} = useCategoriesRoots()

const tab = ref<'makes' | 'sections'>('makes')
const search = ref('')
const query = computed(() => search.value.trim())
const visibleMakes = computed(() => filterMakes(makes.value ?? [], query.value))
const selectedSlug = ref<string | null>(null)
const selectedMake = computed<Make | undefined>(previous =>
  selectCatalogMake(visibleMakes.value, selectedSlug.value, previous),
)

const mobileModelsOpen = ref(false)
const modelsOnly = computed(() => mobile.value && mobileModelsOpen.value)
const showModels = computed(() => !mobile.value || modelsOnly.value)
const modelsByMake = shallowReactive(new Map<string, ModelRequest>())
const modelRequest = computed(() =>
  selectedMake.value ? modelsByMake.get(selectedMake.value.slug) : undefined,
)
const modelSearchQuery = computed(() =>
  open.value && tab.value === 'makes' && makesStatus.value === 'success' &&
  !visibleMakes.value.length && query.value.length >= 2 ? query.value : '',
)
const foundModels = shallowRef<SearchResults['vehicles']>([])
const modelSearchStatus = ref<'idle' | 'pending' | 'success' | 'error'>('idle')
const emptyMakesMessage = computed(() => {
  if (modelSearchStatus.value === 'error') return 'Не удалось найти модели'
  return query.value ? 'Ничего не нашлось' : 'Марок пока нет'
})

const searchInput = useTemplateRef<HTMLInputElement>('searchInput')
const makeList = useTemplateRef<HTMLElement>('makeList')
const modelPanel = useTemplateRef<HTMLElement>('modelPanel')
const backButton = useTemplateRef<HTMLButtonElement>('backButton')
const unavailableImages = ref(new Set<string>())
const variants = useImageVariants()
const productForms = { one: 'товар', few: 'товара', many: 'товаров' }

watch(open, (isOpen) => {
  if (!isOpen) return
  tab.value = 'makes'
  search.value = ''
  selectedSlug.value = null
  mobileModelsOpen.value = false
  if (!makes.value && makesStatus.value !== 'pending') void fetchMakes()
})

watch(query, () => {
  selectedSlug.value = null
  makeList.value?.scrollTo({ top: 0 })
})

watch(modelSearchQuery, (q, _, onCleanup) => {
  foundModels.value = []
  modelSearchStatus.value = q ? 'pending' : 'idle'
  if (!q) return

  let outdated = false
  const timer = setTimeout(async () => {
    const data = await api.get<SearchResults>('/api/v1/search/', { q, page_size: 1 }).catch(() => null)
    if (outdated || q !== modelSearchQuery.value) return
    foundModels.value = data?.vehicles.filter(vehicle => vehicle.kind === 'model') ?? []
    modelSearchStatus.value = data ? 'success' : 'error'
  }, 300)

  onCleanup(() => {
    outdated = true
    clearTimeout(timer)
  })
})

watch(mobile, () => { mobileModelsOpen.value = false })

watch(() => selectedMake.value?.slug, () => {
  modelPanel.value?.scrollTo({ top: 0 })
})

watch(() => open.value && showModels.value ? selectedMake.value : undefined, (make) => {
  if (make && !modelsByMake.has(make.slug)) void loadModels(make)
})

async function loadModels(make = selectedMake.value) {
  if (!make || modelsByMake.get(make.slug)?.status === 'pending') return
  modelsByMake.set(make.slug, { status: 'pending' })
  try {
    const data = await api.get<MakeDetail>('/api/v1/cars/' + encodeURIComponent(make.slug) + '/')
    modelsByMake.set(make.slug, { status: 'success', models: data.models })
  } catch {
    modelsByMake.set(make.slug, { status: 'error' })
  }
}

function focusSearch() {
  if (open.value && !mobile.value) searchInput.value?.focus({ preventScroll: true })
}

async function selectMake(make: Make) {
  selectedSlug.value = make.slug
  if (!mobile.value) return
  mobileModelsOpen.value = true
  await nextTick()
  backButton.value?.focus({ preventScroll: true })
}

async function backToMakes() {
  mobileModelsOpen.value = false
  await nextTick()
  makeList.value?.querySelector<HTMLButtonElement>('[aria-pressed="true"]')?.focus()
}
</script>

<template>
  <v-dialog
    id="storefront-catalog"
    v-model="open"
    aria-labelledby="storefront-catalog-title"
    :fullscreen="mobile"
    :class="{ 'catalog-desktop': !mobile }"
    @after-enter="focusSearch"
  >
    <div class="catalog-dialog" :class="{ 'catalog-mobile': mobile }">
      <div class="catalog-heading">
        <div class="catalog-heading-text">
          <button v-if="modelsOnly" ref="backButton" type="button" class="catalog-action" @click="backToMakes">
            <v-icon icon="mdi-arrow-left" size="18" aria-hidden="true" />
            Все марки
          </button>
          <h2 id="storefront-catalog-title">
            {{ showModels && selectedMake ? 'Лекала для ' + selectedMake.name : 'Каталог' }}
          </h2>
          <NuxtLink
            v-if="showModels && selectedMake"
            :to="selectedMake.path"
            class="catalog-action"
            @click="open = false"
          >
            Все модели {{ selectedMake.name }}
            <v-icon icon="mdi-arrow-right" size="18" aria-hidden="true" />
          </NuxtLink>
        </div>
        <v-btn icon="mdi-close" variant="text" aria-label="Закрыть каталог" @click="open = false" />
      </div>

      <div v-if="!modelsOnly" class="catalog-sidebar">
        <v-tabs v-model="tab" class="catalog-tabs" grow density="compact" aria-label="Разделы окна каталога">
          <v-tab id="catalog-tab-makes" value="makes" aria-controls="catalog-panel-makes">Марки</v-tab>
          <v-tab id="catalog-tab-sections" value="sections" aria-controls="catalog-panel-sections">Разделы</v-tab>
        </v-tabs>

        <div
          v-show="tab === 'makes'"
          id="catalog-panel-makes"
          class="catalog-makes"
          role="tabpanel"
          aria-labelledby="catalog-tab-makes"
        >
          <label class="catalog-search">
            <v-icon icon="mdi-magnify" size="20" aria-hidden="true" />
            <input
              ref="searchInput"
              v-model="search"
              type="search"
              aria-label="Марка или модель"
              placeholder="Марка или модель"
              autocomplete="off"
            >
          </label>

          <div ref="makeList" class="make-list">
            <p v-if="makesStatus === 'idle' || makesStatus === 'pending'" class="catalog-status" role="status">
              Загружаем марки…
            </p>
            <div v-else-if="makesStatus === 'error'" class="catalog-status">
              <p role="status">Не удалось загрузить марки</p>
              <button type="button" class="catalog-action" @click="fetchMakes()">Повторить</button>
            </div>
            <div v-else-if="!visibleMakes.length" class="catalog-status">
              <p v-if="modelSearchStatus === 'pending'" role="status">Ищем модели…</p>
              <ul v-else-if="foundModels.length" aria-label="Найденные модели">
                <li v-for="model in foundModels" :key="model.path">
                  <NuxtLink :to="model.path" class="catalog-row" no-prefetch @click="open = false">
                    {{ model.title }}
                  </NuxtLink>
                </li>
              </ul>
              <p v-else role="status">{{ emptyMakesMessage }}</p>
              <NuxtLink
                v-if="query"
                :to="{ path: '/search/', query: { q: query } }"
                class="catalog-action"
                @click="open = false"
              >
                Искать «{{ query }}» по сайту
              </NuxtLink>
            </div>
            <ul v-else aria-label="Марки автомобилей">
              <li v-for="make in visibleMakes" :key="make.slug">
                <button
                  type="button"
                  class="catalog-row make-button"
                  :aria-pressed="selectedMake?.slug === make.slug"
                  @click="selectMake(make)"
                  @pointerenter="!mobile && $event.pointerType === 'mouse' && selectMake(make)"
                >
                  <span class="make-logo" aria-hidden="true">
                    <img
                      v-if="make.logo && !unavailableImages.has(make.logo)"
                      :src="make.logo"
                      alt=""
                      loading="lazy"
                      @error="make.logo && unavailableImages.add(make.logo)"
                    >
                    <span v-else>{{ make.name.charAt(0).toUpperCase() }}</span>
                  </span>
                  <span>{{ make.name }}</span>
                  <span class="catalog-count">{{ make.count }}</span>
                </button>
              </li>
            </ul>
          </div>
        </div>

        <div
          v-show="tab === 'sections'"
          id="catalog-panel-sections"
          class="catalog-sections"
          role="tabpanel"
          aria-labelledby="catalog-tab-sections"
        >
          <nav aria-label="Разделы каталога">
            <p v-if="categoriesStatus === 'pending'" class="catalog-status" role="status">
              Загружаем категории…
            </p>
            <div v-else-if="categoriesStatus === 'error'" class="catalog-status">
              <p role="status">Не удалось загрузить категории</p>
              <button type="button" class="catalog-action" @click="fetchCategories()">Повторить</button>
            </div>
            <ul v-else-if="categories?.length">
              <li v-for="category in categories" :key="category.path">
                <NuxtLink :to="category.path" class="catalog-row" @click="open = false">
                  <span>{{ category.name }}</span>
                  <span class="catalog-count">{{ category.count }}</span>
                </NuxtLink>
              </li>
            </ul>
            <p v-else class="catalog-status">Категорий пока нет</p>
          </nav>
          <nav v-if="pages.length" class="catalog-information" aria-label="Информация о магазине">
            <ul>
              <li v-for="page in pages" :key="page.path">
                <NuxtLink :to="page.path" class="catalog-row" @click="open = false">{{ page.title }}</NuxtLink>
              </li>
            </ul>
          </nav>
        </div>
      </div>

      <div v-if="showModels && selectedMake" ref="modelPanel" class="catalog-models">
        <template v-if="modelRequest?.status === 'success'">
          <ul v-if="modelRequest.models.length" class="model-grid" aria-label="Модели автомобилей">
            <li v-for="model in modelRequest.models" :key="model.path">
              <NuxtLink :to="model.path" class="model-tile" no-prefetch @click="open = false">
                <span class="model-photo">
                  <img
                    v-if="model.image && !unavailableImages.has(model.image)"
                    :src="variants.src(model.image, 'thumb')"
                    alt=""
                    loading="lazy"
                    @error="model.image && (variants.retry(model.image, 'thumb') || unavailableImages.add(model.image))"
                  >
                  <v-icon v-else icon="mdi-car-side" size="52" aria-hidden="true" />
                </span>
                <span class="model-caption">
                  <strong>{{ model.name }}</strong>
                  <span>{{ formatCount(model.count, productForms) }}</span>
                </span>
              </NuxtLink>
            </li>
          </ul>
          <p v-else class="catalog-status" role="status">Моделей пока нет</p>
        </template>
        <div v-else-if="modelRequest?.status === 'error'" class="catalog-status">
          <p role="status">Не удалось загрузить модели</p>
          <button type="button" class="catalog-action" @click="loadModels()">Повторить</button>
        </div>
        <div v-else class="model-grid" role="status" aria-label="Загружаем модели">
          <v-skeleton-loader v-for="n in 6" :key="n" type="image, list-item-two-line" aria-hidden="true" />
        </div>
      </div>
    </div>
  </v-dialog>
</template>

<style>
@media (width >= 600px) {
  #storefront-catalog.catalog-desktop {
    --catalog-gutter: 20px;
    inset-block-start: var(--app-header-height, 114px);
    align-items: flex-start;
  }

  #storefront-catalog.catalog-desktop > .v-overlay__scrim {
    position: absolute;
  }

  #storefront-catalog.catalog-desktop > .v-overlay__content {
    width: calc(min(100%, 1200px) - 2 * var(--catalog-gutter));
    max-width: none;
    height: min(720px, 100%);
    max-height: 100%;
    margin: 0;
  }
}

@media (600px <= width <= 767px) {
  #storefront-catalog.catalog-desktop {
    --catalog-gutter: 12px;
  }
}
</style>

<style scoped>
.catalog-dialog {
  display: grid;
  grid-template:
    "sidebar heading" auto
    "sidebar models" minmax(0, 1fr)
    / clamp(210px, 29%, 318px) minmax(0, 1fr);
  flex: 1;
  min-height: 0;
  overflow: hidden;
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
}

.catalog-heading {
  grid-area: heading;
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 8px;
  padding: 18px 20px 12px 24px;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.catalog-heading-text {
  min-width: 0;
  overflow-wrap: anywhere;
}

.catalog-heading h2 {
  font-size: clamp(1.125rem, 2.4vw, 1.75rem);
  line-height: 1.25;
}

.catalog-heading h2:not(:focus-visible) {
  outline: none;
}

.catalog-action {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  min-height: 32px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 700;
  text-align: start;
  text-decoration: none;
  overflow-wrap: anywhere;
}

.catalog-action:hover {
  text-decoration: underline;
}

.catalog-sidebar {
  grid-area: sidebar;
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: 6px 12px 0;
  border-inline-end: 1px solid rgb(var(--v-border-color));
  background: rgb(var(--v-theme-chip));
}

.catalog-tabs {
  flex: 0 0 auto;
  margin-bottom: 10px;
}

.catalog-makes {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
}

.catalog-search {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-shrink: 0;
  min-height: 44px;
  margin-bottom: 10px;
  padding-inline: 10px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
}

.catalog-search:focus-within {
  border-color: rgb(var(--v-theme-primary));
}

.catalog-search input {
  width: 100%;
  min-width: 0;
  padding-block: 9px;
  outline: none;
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.875rem;
}

.catalog-search input::placeholder {
  color: rgb(var(--v-theme-muted));
}

.make-list,
.catalog-sections,
.catalog-models {
  overflow-y: auto;
  overscroll-behavior: contain;
}

.make-list {
  flex: 1;
  min-height: 0;
  padding: 2px 3px 6px;
}

.catalog-sections {
  flex: 1;
  min-height: 0;
  padding: 2px 3px 6px;
}

.catalog-sidebar ul,
.model-grid {
  padding: 0;
  list-style: none;
}

.catalog-row {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 44px;
  padding: 4px 8px;
  border: 1px solid transparent;
  border-radius: 8px;
  color: inherit;
  font-size: 0.875rem;
  text-align: start;
  text-decoration: none;
  overflow-wrap: anywhere;
}

.catalog-row:hover {
  background: rgb(var(--v-theme-surface));
}

.make-button[aria-pressed="true"] {
  border-color: rgb(var(--v-theme-primary));
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
}

.catalog-row:focus-visible,
.catalog-action:focus-visible,
.model-tile:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: -2px;
}

.make-logo {
  display: grid;
  flex: 0 0 32px;
  height: 32px;
  place-items: center;
  overflow: hidden;
  border-radius: 50%;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
}

.make-logo img {
  width: 100%;
  height: 100%;
  padding: 3px;
  object-fit: contain;
}

.catalog-count {
  flex-shrink: 0;
  margin-inline-start: auto;
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.catalog-status {
  padding: 8px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}

.catalog-status ul {
  margin: -8px -8px 4px;
}

.catalog-status .catalog-row {
  color: rgb(var(--v-theme-on-surface));
  font-weight: 600;
}

.catalog-information {
  display: none;
}

.catalog-models {
  grid-area: models;
  padding: 16px 24px 24px;
}

.model-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 150px), 1fr));
  gap: 12px;
}

/* Модели марки обычно приходят быстрее 0,2 с: заглушка появляется только при долгой загрузке,
   иначе при переключении марок наведением она мелькает. */
.model-grid[role="status"] {
  animation: catalog-skeleton-in 0.2s ease-out 0.2s both;
}

@keyframes catalog-skeleton-in {
  from {
    opacity: 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .model-grid[role="status"] {
    animation-duration: 0.01s;
  }
}

.model-tile {
  display: block;
  height: 100%;
  overflow: hidden;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 12px;
  color: inherit;
  text-decoration: none;
}

.model-tile:hover,
.model-tile:focus-visible {
  border-color: rgb(var(--v-theme-primary));
}

.model-photo {
  display: grid;
  height: 108px;
  place-items: center;
  background: linear-gradient(rgb(var(--v-theme-chip)), rgb(var(--v-theme-surface)));
  color: rgb(var(--v-theme-muted));
}

.model-photo img {
  width: 100%;
  height: 100%;
  min-height: 0;
  padding: 6px;
  object-fit: contain;
}

.model-caption {
  display: grid;
  gap: 4px;
  padding: 8px 10px 10px;
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}

.model-caption span {
  flex-shrink: 0;
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
  white-space: nowrap;
}

@media (max-width: 767px) {
  .catalog-information {
    display: block;
    margin-top: 8px;
    border-top: 1px solid rgb(var(--v-border-color));
  }
}

.catalog-mobile {
  grid-template:
    "heading" auto
    "content" minmax(0, 1fr)
    / minmax(0, 1fr);
  padding: env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left);
  border-radius: 0;
}

.catalog-mobile .catalog-heading {
  align-items: center;
  padding: 8px 12px 8px 16px;
}

.catalog-mobile .catalog-sidebar,
.catalog-mobile .catalog-models {
  grid-area: content;
  border-inline-end: 0;
}

.catalog-mobile .catalog-models {
  padding-inline: 16px;
}

.catalog-mobile .catalog-search input {
  font-size: 1rem;
}

.catalog-mobile .model-grid {
  grid-template-columns: repeat(auto-fill, minmax(min(100%, 130px), 1fr));
}
</style>
