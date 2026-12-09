<script setup lang="ts">
import { stepImageIndex, swipeImageIndex } from '~/utils/imageCarousel'

const props = defineProps<{ images: { url: string; alt: string }[] }>()
const open = defineModel<boolean>({ default: false })
const index = defineModel<number>('index', { default: 0 })

const current = computed(() => props.images[index.value] ?? props.images[0])
const unavailable = ref(new Set<string>())
let touchStartX = 0

function step(direction: -1 | 1) {
  index.value = stepImageIndex(index.value, direction, props.images.length)
}

function onTouchStart(event: TouchEvent) {
  touchStartX = event.touches[0]?.clientX ?? 0
}

function onTouchEnd(event: TouchEvent) {
  const endX = event.changedTouches[0]?.clientX ?? touchStartX
  index.value = swipeImageIndex(index.value, touchStartX - endX, props.images.length)
}
</script>

<template>
  <v-dialog
    v-model="open"
    fullscreen
    :scrim="false"
    transition="fade-transition"
    aria-label="Фотографии товара"
    @keydown.left.prevent="step(-1)"
    @keydown.right.prevent="step(1)"
  >
    <div class="lightbox" @click.self="open = false">
      <div class="lightbox-bar">
        <span v-if="images.length > 1" aria-live="polite">{{ index + 1 }} / {{ images.length }}</span>
        <button type="button" class="lightbox-close" aria-label="Закрыть фотографии" @click="open = false">
          <v-icon icon="mdi-close" size="28" />
        </button>
      </div>

      <div class="lightbox-stage" @click.self="open = false" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
        <button
          v-if="images.length > 1"
          type="button"
          class="lightbox-arrow"
          aria-label="Предыдущее фото"
          :disabled="index === 0"
          @click="step(-1)"
        >
          <v-icon icon="mdi-chevron-left" size="32" />
        </button>
        <div class="lightbox-frame" @click.self="open = false">
          <img
            v-if="current && !unavailable.has(current.url)"
            :key="current.url"
            :src="current.url"
            :alt="current.alt"
            draggable="false"
            @error="unavailable.add(current.url)"
          >
          <span v-else class="lightbox-missing">Фото недоступно</span>
        </div>
        <button
          v-if="images.length > 1"
          type="button"
          class="lightbox-arrow"
          aria-label="Следующее фото"
          :disabled="index === images.length - 1"
          @click="step(1)"
        >
          <v-icon icon="mdi-chevron-right" size="32" />
        </button>
      </div>

      <div v-if="images.length > 1" class="lightbox-thumbs" role="group" aria-label="Миниатюры фотографий">
        <button
          v-for="(image, thumbIndex) in images"
          :key="image.url + thumbIndex"
          type="button"
          class="lightbox-thumb"
          :aria-label="`Фото ${thumbIndex + 1} из ${images.length}`"
          :aria-pressed="thumbIndex === index"
          @click="index = thumbIndex"
        >
          <img :src="image.url" alt="" loading="lazy" draggable="false">
        </button>
      </div>
    </div>
  </v-dialog>
</template>

<style scoped>
.lightbox {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  width: 100%;
  height: 100dvh;
  background: rgb(10 14 24 / 94%);
  color: #fff;
}

.lightbox-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 52px;
  padding: 8px 12px 8px 20px;
  font-size: 0.9375rem;
}

.lightbox-close,
.lightbox-arrow {
  display: grid;
  place-items: center;
  border: 0;
  border-radius: 50%;
  background: rgb(255 255 255 / 12%);
  color: #fff;
  cursor: pointer;
}

.lightbox-close {
  width: 44px;
  height: 44px;
  margin-left: auto;
}

.lightbox-arrow {
  width: 48px;
  height: 48px;
}

.lightbox-arrow:disabled {
  opacity: 0.3;
  cursor: default;
}

.lightbox-close:hover,
.lightbox-arrow:not(:disabled):hover {
  background: rgb(255 255 255 / 24%);
}

.lightbox-stage {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: clamp(4px, 2vw, 20px);
  min-height: 0;
  padding: 0 clamp(4px, 2vw, 20px);
}

/* Фото вписывается в оставшееся место: при любом размере экрана оно целиком в окне. */
.lightbox-frame {
  position: relative;
  grid-column: 2;
  align-self: stretch;
  min-height: 0;
}

.lightbox-frame img {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  object-fit: contain;
  user-select: none;
}

.lightbox-missing {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  color: rgb(255 255 255 / 70%);
}

.lightbox-thumbs {
  display: flex;
  justify-content: center;
  gap: 8px;
  overflow-x: auto;
  padding: 12px;
  scrollbar-width: none;
}

.lightbox-thumb {
  flex: 0 0 64px;
  height: 52px;
  overflow: hidden;
  padding: 0;
  border: 2px solid transparent;
  border-radius: 8px;
  background: rgb(255 255 255 / 8%);
  opacity: 0.6;
  cursor: pointer;
}

.lightbox-thumb img {
  width: 100%;
  height: 100%;
  object-fit: contain;
}

.lightbox-thumb[aria-pressed='true'],
.lightbox-thumb:hover {
  border-color: rgb(var(--v-theme-primary));
  opacity: 1;
}

@media (max-width: 660px) {
  .lightbox-arrow {
    display: none;
  }

  .lightbox-stage {
    grid-template-columns: 0 minmax(0, 1fr) 0;
  }
}
</style>
