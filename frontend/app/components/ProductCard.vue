<script setup lang="ts">
import type { components } from '~/types/api'
import { formatPrice } from '~/utils/format'
import { hoverImageIndex, swipeImageIndex } from '~/utils/imageCarousel'
import { playableVideos, safeDocuments, type LightboxTab } from '~/utils/productDetail'

const props = withDefaults(
  defineProps<{ card: components['schemas']['Card']; eager?: boolean }>(),
  { eager: false },
)

const photos = computed(() => props.card.images.length ? props.card.images : props.card.image ? [props.card.image] : [])
const lightboxImages = computed(() => photos.value.map(url => ({ url, alt: props.card.name })))
// В просмотре фото — те же вкладки, что на странице товара: видео и файлы инструкций.
const videos = computed(() => playableVideos(props.card.videos ?? []))
const documents = computed(() => safeDocuments(props.card.documents ?? []))
const unavailable = ref(new Set<string>())
const variants = useImageVariants()
const current = ref(0)
// Остальные фото грузятся, только когда на карточку навели или начали листать.
const stackReady = ref(false)
const lightbox = ref(false)
const lightboxIndex = ref(0)
const lightboxTab = ref<LightboxTab>('images')
let touchStartX = 0
let swiped = false

watch(photos, () => {
  current.value = 0
  unavailable.value.clear()
})

function onPointerMove(event: PointerEvent) {
  if (event.pointerType !== 'mouse' || photos.value.length < 2) return
  stackReady.value = true
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  current.value = hoverImageIndex(event.clientX - rect.left, rect.width, photos.value.length)
}

function onTouchStart(event: TouchEvent) {
  stackReady.value = true
  swiped = false
  touchStartX = event.touches[0]?.clientX ?? 0
}

function onTouchEnd(event: TouchEvent) {
  const delta = touchStartX - (event.changedTouches[0]?.clientX ?? touchStartX)
  if (Math.abs(delta) > 10) swiped = true
  current.value = swipeImageIndex(current.value, delta, photos.value.length)
}

function onPhotoClick(event: MouseEvent) {
  if (!swiped) return
  event.preventDefault()
  swiped = false
}

function openLightbox() {
  lightboxIndex.value = current.value
  lightboxTab.value = 'images'
  lightbox.value = true
}
</script>

<template>
  <article class="product-card">
    <div class="product-photo-wrap">
      <NuxtLink
        :to="card.path"
        class="product-photo"
        :aria-label="card.name"
        @pointermove="onPointerMove"
        @pointerleave="current = 0"
        @touchstart.passive="onTouchStart"
        @touchend.passive="onTouchEnd"
        @click="onPhotoClick"
      >
        <template v-for="(url, index) in photos" :key="url + index">
          <img
            v-if="(index === 0 || stackReady) && !unavailable.has(url)"
            :src="variants.src(url, 'card')"
            alt=""
            :loading="eager && index === 0 ? 'eager' : 'lazy'"
            :fetchpriority="eager && index === 0 ? 'high' : undefined"
            :decoding="eager && index === 0 ? 'sync' : 'async'"
            draggable="false"
            class="product-photo-img"
            :class="{ active: index === current }"
            @error="variants.retry(url, 'card') || unavailable.add(url)"
          >
        </template>
        <v-icon
          v-if="!photos.length || unavailable.has(photos[current] ?? '')"
          icon="mdi-car-side"
          size="64"
          aria-hidden="true"
        />
      </NuxtLink>
      <button
        v-if="photos.length"
        type="button"
        class="product-zoom"
        aria-label="Посмотреть фото"
        @click="openLightbox"
      >
        <v-icon icon="mdi-magnify-plus-outline" size="20" />
      </button>
      <div v-if="photos.length > 1" class="product-dots" aria-hidden="true">
        <span v-for="(_, index) in photos" :key="index" :class="{ active: index === current }" />
      </div>
    </div>
    <NuxtLink :to="card.path" class="product-link">
      <div class="product-name">{{ card.name }}</div>
      <div class="product-meta">Арт. {{ card.article }}</div>
      <div v-if="card.kind === 'link'" class="product-meta">{{ card.vehicle.title }}</div>
      <div class="product-price">{{ formatPrice(card.price) }}</div>
    </NuxtLink>
    <details v-if="card.kind === 'product' && card.fitments?.length" class="product-fitments">
      <summary>Выбрать поколение</summary>
      <NuxtLink v-for="fit in card.fitments" :key="fit.path" :to="fit.path" no-prefetch>
        {{ fit.title }}
      </NuxtLink>
    </details>
    <AddToCartButton v-if="(card.price ?? 0) > 0" :item="card.cart_item" class="product-action" />
    <!-- Как на странице товара: без цены — «Узнать цену», форма запроса там. -->
    <v-btn
      v-else
      :to="card.path"
      class="product-action product-request"
      color="primary"
      variant="tonal"
      block
      size="small"
      :aria-label="`Узнать цену: ${card.name}`"
    >
      Узнать цену
    </v-btn>
    <ImageLightbox
      v-if="photos.length"
      v-model="lightbox"
      v-model:index="lightboxIndex"
      v-model:tab="lightboxTab"
      :images="lightboxImages"
      :videos="videos"
      :documents="documents"
    />
  </article>
</template>

<style scoped>
.product-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  padding: clamp(8px, 2vw, 12px);
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  overflow-wrap: anywhere;
}

.product-card:hover,
.product-card:focus-within {
  border-color: rgb(var(--v-theme-primary));
}

.product-fitments {
  font-size: 0.875rem;
  color: rgb(var(--v-theme-primary-darken));
}

.product-fitments summary {
  cursor: pointer;
}

.product-fitments a {
  display: block;
  padding-block: 6px;
  color: inherit;
}

.product-photo-wrap {
  position: relative;
}

.product-photo {
  position: relative;
  display: grid;
  height: clamp(122px, 19vw, 170px);
  overflow: hidden;
  place-items: center;
  border-radius: 10px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-muted));
  touch-action: pan-y;
}

.product-photo-img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  opacity: 0;
  transition: opacity 0.15s;
  user-select: none;
}

.product-photo-img.active {
  opacity: 1;
}

.product-zoom {
  position: absolute;
  right: 6px;
  bottom: 6px;
  display: grid;
  width: 34px;
  height: 34px;
  place-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
  cursor: zoom-in;
  opacity: 0;
  transition: opacity 0.15s;
}

.product-card:hover .product-zoom,
.product-zoom:focus-visible {
  opacity: 1;
}

@media (hover: none) {
  .product-zoom {
    opacity: 1;
  }
}

.product-dots {
  position: absolute;
  bottom: 8px;
  left: 50%;
  display: flex;
  gap: 4px;
  transform: translateX(-50%);
  pointer-events: none;
}

.product-dots span {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: rgba(var(--v-theme-muted), 0.45);
}

.product-dots span.active {
  background: rgb(var(--v-theme-primary));
}

.product-link {
  display: flex;
  flex-direction: column;
  color: inherit;
  text-decoration: none;
}

.product-name {
  display: -webkit-box;
  overflow: hidden;
  min-height: 4.2em;
  margin: 0 0 6px;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.4;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.product-meta {
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
}

.product-action {
  margin-top: auto;
}

/* Кнопка block в Vuetify растягивается по flex (flex: 1 0 auto): в колонке карточки она забирала
   свободную высоту. Размер — как у «В корзину» (AddToCartButton). */
.product-request {
  flex: 0 0 auto;
  min-height: 36px;
  padding-inline: 8px;
  font-weight: 700;
  letter-spacing: normal;
  text-transform: none;
}

.product-price {
  padding-top: 10px;
  font-size: clamp(0.9375rem, 2.4vw, 1.125rem);
  font-weight: 800;
}

@supports (grid-template-rows: subgrid) {
  .product-card {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-row: 1 / -1;
    grid-template-rows: subgrid;
    gap: 0;
    height: auto;
  }

  .product-photo-wrap {
    grid-row: 1;
  }

  .product-link {
    grid-row: 2;
    margin-top: 10px;
  }

  .product-price {
    margin-top: auto;
  }

  .product-fitments {
    grid-row: 3;
    align-self: start;
    margin-top: 10px;
  }

  .product-action {
    grid-row: 4;
    align-self: start;
    margin-top: 10px;
  }
}
</style>
