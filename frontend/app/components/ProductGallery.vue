<script setup lang="ts">
import type { components } from '~/types/api'
import { PRODUCT_GALLERY_SIZES, type ImagePreset } from '~/utils/imageVariant'
import type { LightboxTab } from '~/utils/productDetail'

type Image = components['schemas']['ProductImage']
type Video = components['schemas']['ProductVideo']
type Document = components['schemas']['ProductDocument']
type Item = { type: 'image'; image: Image } | { type: 'video'; video: Video }

const props = withDefaults(
  defineProps<{ images: Image[]; videos?: Video[]; documents?: Document[] }>(),
  { videos: () => [], documents: () => [] },
)

// Как на VDF: видео — такие же элементы галереи, после фото.
const items = computed<Item[]>(() => [
  ...props.images.map(image => ({ type: 'image' as const, image })),
  ...props.videos.map(video => ({ type: 'video' as const, video })),
])
const dialog = ref(false)
const currentIndex = ref(0)
const lightboxIndex = ref(0)
const lightboxTab = ref<LightboxTab>('images')
const hasLightbox = computed(() => props.images.length + props.videos.length + props.documents.length > 0)
// Файлы — не элемент галереи (их не показать в рамке), а отдельная миниатюра в конце полоски.
const showStrip = computed(() => items.value.length > 1 || props.documents.length > 0)
const current = computed(() => items.value[currentIndex.value])
const unavailableImages = ref(new Set<string>())
const strip = ref<HTMLElement | null>(null)
const canScrollBack = ref(false)
const canScrollForward = ref(false)
let resizeObserver: ResizeObserver | undefined

// Миниатюры — колонкой слева от фото (на телефоне строкой под ним); если не влезают — листаются.
function updateScrollButtons() {
  const el = strip.value
  if (!el) return
  canScrollBack.value = el.scrollLeft > 4 || el.scrollTop > 4
  canScrollForward.value = el.scrollLeft + el.clientWidth < el.scrollWidth - 4
    || el.scrollTop + el.clientHeight < el.scrollHeight - 4
}

function scrollStrip(direction: 1 | -1) {
  const el = strip.value
  el?.scrollBy({ left: direction * el.clientWidth * 0.8, top: direction * el.clientHeight * 0.8, behavior: 'smooth' })
}

onMounted(() => {
  updateScrollButtons()
  if (strip.value && 'ResizeObserver' in window) {
    resizeObserver = new ResizeObserver(updateScrollButtons)
    resizeObserver.observe(strip.value)
  }
})
onBeforeUnmount(() => resizeObserver?.disconnect())

watch(currentIndex, async (index) => {
  await nextTick()
  const thumb = strip.value?.children[index] as HTMLElement | undefined
  thumb?.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'smooth' })
})

watch(items, () => {
  dialog.value = false
  currentIndex.value = 0
  unavailableImages.value.clear()
  nextTick(updateScrollButtons)
})

// Фото в списке идут первыми, поэтому номер в просмотре совпадает с номером в галерее.
watch(lightboxIndex, (index) => {
  if (dialog.value && lightboxTab.value === 'images') currentIndex.value = index
})

function openLightbox() {
  lightboxIndex.value = currentIndex.value
  lightboxTab.value = 'images'
  dialog.value = true
}

function openFiles() {
  lightboxTab.value = 'files'
  dialog.value = true
}

function videoLabel(video: Video) {
  return video.title.startsWith('Инструкция') ? 'Инструкция' : 'Видео'
}

const variants = useImageVariants()

function onImageError(url: string, preset: ImagePreset) {
  if (!variants.retry(url, preset)) unavailableImages.value.add(url)
}
</script>

<template>
  <div class="product-gallery">
    <button
      v-if="current?.type === 'image'"
      class="gallery-stage gallery-preview"
      type="button"
      aria-label="Открыть фотографии во весь экран"
      @click="openLightbox"
    >
      <img
        v-if="!unavailableImages.has(current.image.url)"
        :key="current.image.url"
        fetchpriority="high"
        decoding="sync"
        :src="variants.src(current.image.url, 'large')"
        :srcset="variants.srcset(current.image.url)"
        :sizes="variants.srcset(current.image.url) ? PRODUCT_GALLERY_SIZES : undefined"
        :alt="current.image.alt"
        @error="onImageError(current.image.url, 'large')"
      >
      <span v-else class="gallery-placeholder">Фото недоступно</span>
      <span class="gallery-expand" aria-hidden="true">
        <v-icon icon="mdi-magnify-plus-outline" size="22" />
      </span>
    </button>

    <div v-else-if="current?.type === 'video'" class="gallery-stage">
      <ProductVideo :key="current.video.url" :video="current.video" />
    </div>

    <div v-else class="gallery-stage gallery-placeholder">
      <v-icon icon="mdi-image-outline" size="48" aria-hidden="true" />
      <span>Фото пока нет</span>
    </div>
    <ImageLightbox
      v-if="hasLightbox"
      v-model="dialog"
      v-model:index="lightboxIndex"
      v-model:tab="lightboxTab"
      :images="images"
      :videos="videos"
      :documents="documents"
    />

    <div
      v-if="showStrip"
      class="gallery-strip"
      :class="{ 'gallery-strip--more': canScrollForward, 'gallery-strip--before': canScrollBack }"
    >
      <button
        v-show="canScrollBack"
        type="button"
        class="gallery-scroll gallery-scroll--back"
        aria-label="Предыдущие миниатюры"
        tabindex="-1"
        @click="scrollStrip(-1)"
      >
        <v-icon icon="mdi-chevron-left" size="22" class="gallery-scroll-icon" />
      </button>
      <div ref="strip" class="gallery-thumbs" role="group" aria-label="Фото, видео и файлы товара" @scroll.passive="updateScrollButtons">
      <button
        v-for="(item, index) in items"
        :key="index"
        type="button"
        class="gallery-thumb"
        :class="{ 'gallery-thumb--video': item.type === 'video' }"
        :aria-label="item.type === 'image' ? `Фото ${index + 1} из ${images.length}` : item.video.title"
        :aria-pressed="currentIndex === index"
        @click="currentIndex = index"
      >
        <template v-if="item.type === 'image'">
          <img
            v-if="!unavailableImages.has(item.image.url)"
            :src="variants.src(item.image.url, 'thumb')"
            alt=""
            loading="lazy"
            decoding="async"
            @error="onImageError(item.image.url, 'thumb')"
          >
          <v-icon v-else icon="mdi-image-off-outline" aria-hidden="true" />
        </template>
        <template v-else>
          <v-icon icon="mdi-play-circle" size="26" aria-hidden="true" />
          <span class="gallery-thumb-label">{{ videoLabel(item.video) }}</span>
        </template>
      </button>
      <button
        v-if="documents.length"
        type="button"
        class="gallery-thumb gallery-thumb--video gallery-thumb--files"
        :aria-label="'Файлы для скачивания: ' + documents.length"
        @click="openFiles"
      >
        <v-icon icon="mdi-file-document-outline" size="26" aria-hidden="true" />
        <span class="gallery-thumb-label">Файлы</span>
      </button>
      </div>
      <button
        v-show="canScrollForward"
        type="button"
        class="gallery-scroll gallery-scroll--forward"
        aria-label="Следующие миниатюры"
        tabindex="-1"
        @click="scrollStrip(1)"
      >
        <v-icon icon="mdi-chevron-right" size="22" class="gallery-scroll-icon" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.product-gallery {
  /* Страница товара может задать высоту по правому блоку через --gallery-height. */
  --stage-height: var(--gallery-height, clamp(240px, 42vw, 380px));
  display: grid;
  grid-template-areas:
    "stage"
    "thumbs";
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  row-gap: 8px;
}

.gallery-stage {
  grid-area: stage;
  position: relative;
  display: grid;
  width: 100%;
  height: var(--stage-height);
  overflow: hidden;
  place-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.gallery-preview {
  cursor: zoom-in;
}

.gallery-stage img,
.gallery-thumb img {
  display: block;
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

.gallery-expand {
  position: absolute;
  right: 12px;
  bottom: 12px;
  display: grid;
  width: 40px;
  height: 40px;
  place-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
}

.gallery-placeholder {
  display: grid;
  align-content: center;
  justify-items: center;
  gap: 8px;
  color: rgb(var(--v-theme-muted));
  text-align: center;
}

.gallery-strip {
  position: relative;
  grid-area: thumbs;
  align-self: start;
  min-width: 0;
}

/* Одна строка: на широком экране миниатюры чуть сжимаются, чтобы влезть; на узком — листаются. */
.gallery-thumbs {
  display: flex;
  gap: 8px;
  padding: 2px;
  overflow-x: auto;
  overscroll-behavior-x: contain;
  scroll-padding: 2px;
  scroll-snap-type: x proximity;
  scrollbar-width: none;
}

.gallery-thumbs::-webkit-scrollbar {
  display: none;
}

.gallery-thumb {
  display: grid;
  flex: none;
  width: 68px;
  height: 56px;
  overflow: hidden;
  place-items: center;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
  cursor: pointer;
  scroll-snap-align: start;
}

.gallery-thumb--video {
  width: 76px;

  align-content: center;
  gap: 2px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-primary));
}

.gallery-thumb-label {
  max-width: 100%;
  padding-inline: 2px;
  overflow: hidden;
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.625rem;
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.gallery-scroll {
  position: absolute;
  top: 50%;
  z-index: 1;
  display: grid;
  width: 32px;
  height: 32px;
  place-items: center;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 50%;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 2px 8px rgba(var(--v-theme-on-surface), 0.12);
  color: rgb(var(--v-theme-on-surface));
  cursor: pointer;
  transform: translateY(-50%);
}

.gallery-scroll--back {
  left: -6px;
}

.gallery-scroll--forward {
  right: -6px;
}

/* Край затухает, если дальше есть ещё миниатюры. */
.gallery-strip--more .gallery-thumbs {
  mask-image: linear-gradient(to right, #000 82%, transparent);
}

.gallery-strip--before .gallery-thumbs {
  mask-image: linear-gradient(to left, #000 82%, transparent);
}

.gallery-strip--more.gallery-strip--before .gallery-thumbs {
  mask-image: linear-gradient(to right, transparent, #000 18%, #000 82%, transparent);
}

/* Как на VDF: на широком экране миниатюры колонкой слева, высотой с основное фото. */
@media (min-width: 600px) {
  .product-gallery {
    grid-template-areas: "thumbs stage";
    grid-template-columns: 80px minmax(0, 1fr);
    column-gap: 10px;
  }

  .gallery-thumbs {
    flex-direction: column;
    max-height: var(--stage-height);
    overflow-x: hidden;
    overflow-y: auto;
    overscroll-behavior: contain;
    scroll-snap-type: y proximity;
  }

  .gallery-thumb,
  .gallery-thumb--video {
    width: 76px;
    height: 64px;
  }

  .gallery-strip--more .gallery-thumbs {
    mask-image: linear-gradient(to bottom, #000 82%, transparent);
  }

  .gallery-strip--before .gallery-thumbs {
    mask-image: linear-gradient(to top, #000 82%, transparent);
  }

  .gallery-strip--more.gallery-strip--before .gallery-thumbs {
    mask-image: linear-gradient(to bottom, transparent, #000 18%, #000 82%, transparent);
  }

  .gallery-scroll {
    left: 50%;
    transform: translateX(-50%);
  }

  .gallery-scroll--back {
    top: -6px;
  }

  .gallery-scroll--forward {
    top: auto;
    right: auto;
    bottom: -6px;
  }

  .gallery-scroll-icon {
    transform: rotate(90deg);
  }
}

/* На телефоне листают пальцем; стрелки только мешали бы нажимать миниатюры. */
@media (hover: none) {
  .gallery-scroll {
    display: none;
  }
}

.gallery-thumb[aria-pressed='true'],
.gallery-thumb:hover {
  border-color: rgb(var(--v-theme-primary));
}

.gallery-thumb:focus-visible,
.gallery-preview:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: -2px;
}
</style>
