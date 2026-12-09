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
</script>

<template>
  <div class="product-gallery">
    <button
      v-if="currentImage"
      class="gallery-stage gallery-preview"
      type="button"
      aria-label="Открыть фотографии во весь экран"
      @click="dialog = true"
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
        <v-icon icon="mdi-magnify-plus-outline" size="22" />
      </span>
    </button>

    <div v-else class="gallery-stage gallery-placeholder">
      <v-icon icon="mdi-image-outline" size="48" aria-hidden="true" />
      <span>Фото пока нет</span>
    </div>
    <ImageLightbox v-model="dialog" v-model:index="currentIndex" :images="images" />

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
</style>
