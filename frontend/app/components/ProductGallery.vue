<script setup lang="ts">
import type { components } from '~/types/api'

const props = defineProps<{ images: components['schemas']['ProductImage'][] }>()

const dialog = ref(false)
const currentIndex = ref(0)
const currentImage = computed(() => props.images[currentIndex.value])
const unavailableImages = ref(new Set<string>())
const photoUnavailable = computed(() => currentImage.value && unavailableImages.value.has(currentImage.value.url))

watch(() => props.images, () => {
  dialog.value = false
  currentIndex.value = 0
  unavailableImages.value.clear()
})

function markUnavailable(event: Event) {
  const src = (event.currentTarget as HTMLImageElement).getAttribute('src')
  if (src) unavailableImages.value.add(src)
}

function movePhoto(direction: -1 | 1) {
  const next = currentIndex.value + direction
  if (next >= 0 && next < props.images.length) currentIndex.value = next
}
</script>

<template>
  <div class="product-gallery">
    <v-dialog
      v-if="currentImage"
      v-model="dialog"
      fullscreen
      aria-label="Фотографии товара"
      @keydown.left.prevent="movePhoto(-1)"
      @keydown.right.prevent="movePhoto(1)"
    >
      <template #activator="{ props: activatorProps }">
        <button
          v-bind="activatorProps"
          class="gallery-stage gallery-preview"
          type="button"
          aria-label="Открыть фотографии во весь экран"
        >
          <img
            v-if="!photoUnavailable"
            :key="currentImage.url"
            :src="currentImage.url"
            :alt="currentImage.alt"
            @error="markUnavailable"
          >
          <span v-else class="gallery-placeholder">Фото недоступно</span>
          <span class="gallery-expand" aria-hidden="true">
            <v-icon icon="mdi-fullscreen" size="24" />
          </span>
        </button>
      </template>

      <v-card class="gallery-dialog">
        <v-toolbar color="surface" density="compact">
          <v-toolbar-title><span aria-live="polite">Фото {{ currentIndex + 1 }} из {{ images.length }}</span></v-toolbar-title>
          <v-btn icon="mdi-close" aria-label="Закрыть фотографии" @click="dialog = false" />
        </v-toolbar>

        <div class="gallery-dialog-body">
          <v-btn
            v-if="images.length > 1"
            icon="mdi-chevron-left"
            variant="tonal"
            aria-label="Предыдущее фото"
            :aria-disabled="currentIndex === 0"
            @click="movePhoto(-1)"
          />
          <div class="gallery-dialog-image">
            <img
              v-if="!photoUnavailable"
              :key="currentImage.url"
              :src="currentImage.url"
              :alt="currentImage.alt"
              @error="markUnavailable"
            >
            <span v-else class="gallery-placeholder">Фото недоступно</span>
          </div>
          <v-btn
            v-if="images.length > 1"
            icon="mdi-chevron-right"
            variant="tonal"
            aria-label="Следующее фото"
            :aria-disabled="currentIndex === images.length - 1"
            @click="movePhoto(1)"
          />
        </div>
      </v-card>
    </v-dialog>

    <div v-else class="gallery-stage gallery-placeholder">
      <v-icon icon="mdi-image-outline" size="48" aria-hidden="true" />
      <span>Фото пока нет</span>
    </div>

    <div v-if="images.length > 1" class="gallery-thumbs" role="group" aria-label="Миниатюры фотографий">
      <button
        v-for="(image, index) in images"
        :key="index"
        type="button"
        class="gallery-thumb"
        :aria-label="`Фото ${index + 1} из ${images.length}`"
        :aria-pressed="currentIndex === index"
        @click="currentIndex = index"
      >
        <img v-if="!unavailableImages.has(image.url)" :src="image.url" alt="" loading="lazy" @error="markUnavailable">
        <v-icon v-else icon="mdi-image-off-outline" aria-hidden="true" />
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
.gallery-dialog-image img,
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

.gallery-thumbs {
  display: flex;
  gap: 10px;
  overflow-x: auto;
  scrollbar-width: none;
  margin: 8px -2px 0;
  padding: 2px;
}

.gallery-thumbs::-webkit-scrollbar {
  display: none;
}

.gallery-thumb {
  display: grid;
  flex: 0 0 76px;
  height: 60px;
  overflow: hidden;
  place-items: center;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
  cursor: pointer;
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

.gallery-dialog {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  height: 100%;
}

.gallery-dialog-body {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  grid-template-rows: minmax(0, 1fr);
  align-items: center;
  gap: clamp(4px, 1.5vw, 16px);
  padding: clamp(6px, 2vw, 24px);
  background: rgb(var(--v-theme-background));
}

.gallery-dialog-body :deep(.v-btn[aria-disabled='true']) {
  opacity: 0.45;
  cursor: default;
}

.gallery-dialog-image {
  display: grid;
  grid-column: 2;
  align-self: stretch;
  min-height: 0;
  place-items: center;
}
</style>
