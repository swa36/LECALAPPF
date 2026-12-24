<script setup lang="ts">
import type { components } from '~/types/api'
import { pushEcommerce, ymProductFromDetail } from '~/utils/ecommerce'
import { formatProductionTime } from '~/utils/format'
import {
  FITS_LIST_LIMIT, fitsToggleLabel, generationLinkLabel, playableVideos, priceRequestMessage, productBreadcrumbs,
  productPageHead, productSpecs, safeDocuments,
} from '~/utils/productDetail'

const props = defineProps<{
  detail: components['schemas']['ProductDetail'] | components['schemas']['LinkDetail']
}>()

const { public: { siteUrl } } = useRuntimeConfig()
const breadcrumbs = computed(() => productBreadcrumbs(props.detail))
const currentGeneration = computed(() => props.detail.vehicle?.generation.path)
const videos = computed(() => playableVideos(props.detail.videos))
const documents = computed(() => safeDocuments(props.detail.documents))
const specs = computed(() => productSpecs(props.detail))
// Длинный список прячем, чтобы кнопка покупки оставалась на первом экране.
const SPECS_COLLAPSED = 5
const specsExpanded = ref(false)
const visibleSpecs = computed(() => specsExpanded.value ? specs.value : specs.value.slice(0, SPECS_COLLAPSED))
const fitsDropdown = computed(() => props.detail.vehicles.length > FITS_LIST_LIMIT)
const fitsOpen = ref(false)
const fitsBox = ref<HTMLElement | null>(null)
const fitsId = useId()

function closeFitsOutside(event: Event) {
  if (fitsBox.value && !fitsBox.value.contains(event.target as Node)) fitsOpen.value = false
}

function closeFitsOnEscape(event: KeyboardEvent) {
  if (event.key !== 'Escape' || !fitsOpen.value) return
  fitsOpen.value = false
  fitsBox.value?.querySelector<HTMLElement>('.fits-toggle')?.focus()
}

watch(fitsOpen, (open) => {
  if (!import.meta.client) return
  if (open) {
    document.addEventListener('pointerdown', closeFitsOutside)
    document.addEventListener('keydown', closeFitsOnEscape)
  } else {
    document.removeEventListener('pointerdown', closeFitsOutside)
    document.removeEventListener('keydown', closeFitsOnEscape)
  }
})
onBeforeUnmount(() => { fitsOpen.value = false })

// Галерея высотой с правый блок от названия до кнопки покупки при свёрнутых характеристиках.
// Раскрытые характеристики её не растягивают: высота запоминается до раскрытия.
const GALLERY_MIN_HEIGHT = 300
const titleEl = ref<HTMLElement | null>(null)
const buyBox = ref<{ $el: HTMLElement } | null>(null)
const overview = ref<HTMLElement | null>(null)
const galleryHeight = ref<number | null>(null)
let overviewObserver: ResizeObserver | undefined
const twoColumns = import.meta.client ? window.matchMedia('(min-width: 768px)') : null

function measureGallery() {
  if (!twoColumns?.matches) {
    galleryHeight.value = null
    return
  }
  if (specsExpanded.value) return
  const top = titleEl.value?.getBoundingClientRect().top
  const bottom = buyBox.value?.$el.getBoundingClientRect().bottom
  if (top === undefined || bottom === undefined) return
  galleryHeight.value = Math.max(GALLERY_MIN_HEIGHT, Math.round(bottom - top))
}

onMounted(() => {
  measureGallery()
  if (overview.value && 'ResizeObserver' in window) {
    overviewObserver = new ResizeObserver(measureGallery)
    overviewObserver.observe(overview.value)
  }
})
onBeforeUnmount(() => overviewObserver?.disconnect())

watch(() => props.detail.path, () => {
  specsExpanded.value = false
  fitsOpen.value = false
  nextTick(measureGallery)
})

// Просмотр карточки: при открытии и при переходе на другой товар (компонент переиспользуется).
watch(() => props.detail.path, () => pushEcommerce('detail', [ymProductFromDetail(props.detail)]), { immediate: import.meta.client })

useHead(() => productPageHead(props.detail, siteUrl))
</script>

<template>
  <article class="product-detail">
    <Breadcrumbs :items="breadcrumbs" />

    <div ref="overview" class="product-overview">
      <header ref="titleEl" class="product-title">
        <h1 class="product-heading">{{ detail.name }}</h1>
        <p class="product-article">Артикул {{ detail.article }}</p>
      </header>

      <ProductGallery
        class="product-gallery-area"
        :style="galleryHeight ? { '--gallery-height': `${galleryHeight}px` } : undefined"
        :images="detail.images"
        :videos="videos"
        :documents="documents"
      />

      <div class="product-specs">
      <dl id="product-specs-list" aria-label="Характеристики">
        <div v-for="(spec, index) in visibleSpecs" :key="index" class="spec-row">
          <dt>{{ spec.name }}</dt>
          <span class="spec-leader" aria-hidden="true" />
          <dd>{{ spec.value }}</dd>
        </div>
        <div class="spec-row">
          <dt>Наличие</dt>
          <span class="spec-leader" aria-hidden="true" />
          <dd class="spec-stock">{{ formatProductionTime(detail.production_time) }}</dd>
        </div>
      </dl>
      <button
        v-if="specs.length > SPECS_COLLAPSED"
        type="button"
        class="specs-toggle"
        aria-controls="product-specs-list"
        :aria-expanded="specsExpanded"
        @click="specsExpanded = !specsExpanded"
      >
        {{ specsExpanded ? 'Свернуть характеристики' : `Все характеристики (${specs.length})` }}
      </button>
      </div>

      <ProductBuyBox
        :key="detail.path"
        ref="buyBox"
        class="product-buy"
        :item="detail.cart_item"
        :price="detail.price"
        :price-request="priceRequestMessage(detail)"
      />

      <section v-if="detail.vehicles.length" ref="fitsBox" class="product-fits">
        <h2 :id="`${fitsId}-title`">Совместимые автомобили</h2>
        <button
          v-if="fitsDropdown"
          type="button"
          class="fits-toggle"
          :aria-expanded="fitsOpen"
          :aria-controls="`${fitsId}-list`"
          @click="fitsOpen = !fitsOpen"
        >
          <span>{{ fitsToggleLabel(detail.vehicles.length) }}</span>
          <v-icon icon="mdi-chevron-down" size="22" class="fits-chevron" aria-hidden="true" />
        </button>
        <!-- Ссылки всегда в разметке, даже в закрытом списке: их видят поисковики. -->
        <ul
          v-show="!fitsDropdown || fitsOpen"
          :id="`${fitsId}-list`"
          :class="{ 'fits-menu': fitsDropdown }"
          :aria-labelledby="`${fitsId}-title`"
        >
          <li v-for="vehicle in detail.vehicles" :key="vehicle.path">
            <span v-if="vehicle.path === currentGeneration" class="vehicle-row vehicle-current" aria-current="true">
              {{ vehicle.title }} <small>вы здесь</small>
            </span>
            <NuxtLink v-else :to="`${vehicle.path}${detail.slug}/`" class="vehicle-row">
              {{ vehicle.title }} <v-icon icon="mdi-arrow-right" size="16" aria-hidden="true" />
            </NuxtLink>
          </li>
        </ul>
      </section>
    </div>

    <nav v-if="detail.vehicle" class="product-generation" aria-label="Другие лекала для этого автомобиля">
      <NuxtLink :to="detail.vehicle.generation.path" class="product-generation-link">
        {{ generationLinkLabel(detail.vehicle) }}
        <v-icon icon="mdi-arrow-right" size="18" aria-hidden="true" />
      </NuxtLink>
    </nav>

    <section v-if="detail.description" class="product-about" aria-labelledby="product-about-title">
      <h2 id="product-about-title">Описание</h2>
      <p class="product-description">{{ detail.description }}</p>
    </section>

    <BlogProductArticles :slug="detail.slug" :generation-path="currentGeneration" />
  </article>
</template>

<style scoped>
.product-detail {
  overflow-wrap: anywhere;
}

/* Как на VDF: галерея слева, справа название, характеристики, покупка. На телефоне — по порядку важности. */
.product-overview {
  display: grid;
  grid-template-areas:
    "gallery title"
    "gallery specs"
    "gallery buy"
    "gallery fits";
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  grid-template-rows: auto auto auto 1fr;
  column-gap: clamp(20px, 3vw, 40px);
  margin-top: 12px;
}

.product-title {
  grid-area: title;
}

.product-gallery-area {
  grid-area: gallery;
  align-self: start;
}

.product-specs {
  grid-area: specs;
}

.product-buy {
  grid-area: buy;
  margin-top: 20px;
}

.product-fits {
  grid-area: fits;
}

.product-heading {
  font-size: clamp(1.375rem, 2.6vw, 1.875rem);
  font-weight: 800;
  line-height: 1.22;
  text-wrap: balance;
}

.product-article {
  margin: 6px 0 18px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

/* Строки ведёт пунктир — та же «линия реза», что в логотипе: лекала и есть выкройки. */
.spec-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  padding-block: 5px;
  font-size: 0.9375rem;
  line-height: 1.4;
}

.spec-row dt {
  flex: 0 1 auto;
  max-width: 48%;
  color: rgb(var(--v-theme-muted));
}

.spec-leader {
  flex: 1 1 24px;
  min-width: 24px;
  border-bottom: 1px dashed rgba(var(--v-theme-muted), 0.45);
  transform: translateY(-0.3em);
}

.spec-row dd {
  flex: 0 1 auto;
  max-width: 52%;
  margin: 0;
  font-weight: 600;
  text-align: right;
  white-space: pre-wrap;
}

.specs-toggle {
  margin-top: 6px;
  padding: 0;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
  text-underline-offset: 3px;
}

.specs-toggle:hover,
.specs-toggle:focus-visible {
  text-decoration: underline;
}

.spec-stock {
  display: inline-flex;
  align-items: baseline;
  gap: 7px;
}

.spec-stock::before {
  flex: 0 0 8px;
  height: 8px;
  border-radius: 50%;
  background: #349762;
  content: '';
}

.product-fits {
  margin-top: 20px;
  padding-top: 14px;
  border-top: 1px solid rgb(var(--v-border-color));
}

.product-fits h2 {
  margin-bottom: 8px;
  font-size: 1rem;
  font-weight: 700;
}

.product-fits {
  position: relative;
}

.product-fits ul {
  display: grid;
  gap: 4px;
  padding: 0;
  list-style: none;
}

.fits-toggle {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: 48px;
  padding: 8px 12px 8px 14px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
  color: inherit;
  font-size: 0.9375rem;
  font-weight: 600;
  cursor: pointer;
}

.fits-toggle:hover,
.fits-toggle[aria-expanded='true'] {
  border-color: rgb(var(--v-theme-primary));
}

.fits-toggle:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

.fits-chevron {
  transition: transform 0.15s ease;
}

.fits-toggle[aria-expanded='true'] .fits-chevron {
  transform: rotate(180deg);
}

/* Выпадает поверх описания, а не отодвигает его. */
.product-fits .fits-menu {
  position: absolute;
  right: 0;
  left: 0;
  z-index: 5;
  max-height: min(320px, 60vh);
  margin-top: 6px;
  padding: 6px;
  overflow-y: auto;
  overscroll-behavior: contain;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 12px 32px rgba(var(--v-theme-on-surface), 0.16);
}

@media (prefers-reduced-motion: reduce) {
  .fits-chevron {
    transition: none;
  }
}

.vehicle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 40px;
  padding: 6px 10px;
  border-radius: 8px;
  color: inherit;
  font-size: 0.875rem;
  text-decoration: none;
}

.vehicle-current,
.vehicle-row:hover,
.vehicle-row:focus-visible {
  background: rgba(var(--v-theme-primary), 0.1);
  color: rgb(var(--v-theme-primary-darken));
}

.vehicle-current small {
  flex-shrink: 0;
  font-weight: 600;
  white-space: nowrap;
}

.product-generation {
  margin-top: clamp(20px, 3vw, 28px);
}

.product-generation-link {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-weight: 700;
  color: rgb(var(--v-theme-primary-darken));
  text-decoration: none;
}

.product-generation-link:hover {
  text-decoration: underline;
}

.product-about {
  margin-top: clamp(28px, 4vw, 44px);
  padding-top: clamp(20px, 3vw, 28px);
  border-top: 1px solid rgb(var(--v-border-color));
}

.product-about h2 {
  margin-bottom: 10px;
  font-size: 1.25rem;
  font-weight: 800;
}

.product-description {
  line-height: 1.65;
  white-space: pre-wrap;
}

@media (max-width: 767px) {
  .product-overview {
    grid-template-areas:
      "title"
      "gallery"
      "buy"
      "specs"
      "fits";
    grid-template-columns: minmax(0, 1fr);
    grid-template-rows: none;
  }

  .product-buy {
    margin-block: 16px 12px;
  }
}
</style>
