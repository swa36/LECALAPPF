<script setup lang="ts">
import type { components } from '~/types/api'

// limit — сколько миниатюр показать; на последней — сколько ещё фото откроется в просмотре.
const props = defineProps<{ photos: components['schemas']['ReviewPhoto'][]; name: string; limit?: number }>()

const variants = useImageVariants()
const open = ref(false)
const index = ref(0)
const shown = computed(() => props.photos.slice(0, props.limit ?? props.photos.length))
const rest = computed(() => props.photos.length - shown.value.length)
const images = computed(() => props.photos.map(photo => ({ url: photo.url, alt: `Фото из отзыва: ${props.name}` })))

function show(position: number) {
  index.value = position
  open.value = true
}
</script>

<template>
  <div class="review-photos">
    <button
      v-for="(photo, position) in shown"
      :key="photo.url"
      type="button"
      class="review-photo"
      :aria-label="`Открыть фото ${position + 1} из ${photos.length}`"
      @click="show(position)"
    >
      <img
        :src="variants.src(photo.url, 'thumb')"
        alt=""
        loading="lazy"
        width="72"
        height="72"
        @error="variants.retry(photo.url, 'thumb')"
      >
      <span v-if="rest && position === shown.length - 1" class="review-photo-rest" aria-hidden="true">+{{ rest }}</span>
    </button>
    <ImageLightbox v-model="open" v-model:index="index" :images="images" />
  </div>
</template>

<style scoped>
.review-photos {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.review-photo {
  position: relative;
  flex: 0 0 auto;
  width: 72px;
  height: 72px;
  padding: 0;
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-chip));
  cursor: zoom-in;
}

.review-photo:hover {
  border-color: rgb(var(--v-theme-primary));
}

.review-photo:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

.review-photo img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.review-photo-rest {
  position: absolute;
  right: 4px;
  bottom: 4px;
  padding: 1px 6px;
  border-radius: 8px;
  background: #101832cc;
  color: #fff;
  font-size: 0.75rem;
  font-weight: 700;
}
</style>
