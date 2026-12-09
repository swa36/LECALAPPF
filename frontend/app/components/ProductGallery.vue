<script setup lang="ts">
import type { components } from '~/types/api'

type Image = components['schemas']['ProductImage']
type Video = components['schemas']['ProductVideo']
type Item = { type: 'image'; image: Image } | { type: 'video'; video: Video }

const props = withDefaults(defineProps<{ images: Image[]; videos?: Video[] }>(), { videos: () => [] })

// Как на VDF: видео — такие же элементы галереи, после фото.
const items = computed<Item[]>(() => [
  ...props.images.map(image => ({ type: 'image' as const, image })),
  ...props.videos.map(video => ({ type: 'video' as const, video })),
])
const dialog = ref(false)
const currentIndex = ref(0)
const lightboxIndex = ref(0)
const current = computed(() => items.value[currentIndex.value])
const unavailableImages = ref(new Set<string>())

watch(items, () => {
  dialog.value = false
  currentIndex.value = 0
  unavailableImages.value.clear()
})

// Фото в списке идут первыми, поэтому номер в просмотре совпадает с номером в галерее.
watch(lightboxIndex, (index) => {
  if (dialog.value) currentIndex.value = index
})

function openLightbox() {
  lightboxIndex.value = currentIndex.value
  dialog.value = true
}

function videoLabel(video: Video) {
  return video.title.startsWith('Инструкция') ? 'Инструкция' : 'Видео'
}

function markUnavailable(event: Event) {
  const src = (event.currentTarget as HTMLImageElement).getAttribute('src')
  if (src) unavailableImages.value.add(src)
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
        :src="current.image.url"
        :alt="current.image.alt"
        @error="markUnavailable"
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
    <ImageLightbox v-if="images.length" v-model="dialog" v-model:index="lightboxIndex" :images="images" />

    <div v-if="items.length > 1" class="gallery-thumbs" role="group" aria-label="Фото и видео товара">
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
          <img v-if="!unavailableImages.has(item.image.url)" :src="item.image.url" alt="" loading="lazy" @error="markUnavailable">
          <v-icon v-else icon="mdi-image-off-outline" aria-hidden="true" />
        </template>
        <template v-else>
          <v-icon icon="mdi-play-circle" size="26" aria-hidden="true" />
          <span class="gallery-thumb-label">{{ videoLabel(item.video) }}</span>
        </template>
      </button>
    </div>
  </div>
</template>

<style scoped>
.gallery-stage {
  position: relative;
  display: grid;
  width: 100%;
  height: clamp(240px, 42vw, 380px);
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

/* Миниатюры переносятся на новую строку: видео и инструкция в конце всегда на виду. */
.gallery-thumbs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px -2px 0;
  padding: 2px;
}

.gallery-thumb {
  display: grid;
  flex: 0 0 68px;
  height: 56px;
  overflow: hidden;
  place-items: center;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
  cursor: pointer;
}

.gallery-thumb--video {
  align-content: center;
  gap: 2px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-primary));
}

.gallery-thumb-label {
  max-width: 68px;
  overflow: hidden;
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.625rem;
  line-height: 1.2;
  text-overflow: ellipsis;
  white-space: nowrap;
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
