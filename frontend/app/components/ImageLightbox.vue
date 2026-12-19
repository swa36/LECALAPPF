<script setup lang="ts">
import type { components } from '~/types/api'
import { stepImageIndex, swipeImageIndex } from '~/utils/imageCarousel'
import { documentIcon, formatFileSize, type LightboxTab } from '~/utils/productDetail'

const props = withDefaults(defineProps<{
  images: { url: string; alt: string }[]
  videos?: components['schemas']['ProductVideo'][]
  documents?: components['schemas']['ProductDocument'][]
}>(), { videos: () => [], documents: () => [] })
const open = defineModel<boolean>({ default: false })
const variants = useImageVariants()
const index = defineModel<number>('index', { default: 0 })
const tab = defineModel<LightboxTab>('tab', { default: 'images' })

// Как на VDF: вкладки «Фото», «Видео», «Файлы для скачивания»; пустые не показываем.
const tabs = computed(() => [
  { value: 'images' as const, label: 'Фото', count: props.images.length },
  { value: 'videos' as const, label: 'Видео', count: props.videos.length },
  { value: 'files' as const, label: 'Файлы для скачивания', count: props.documents.length },
].filter(item => item.count > 0))
const activeTab = computed<LightboxTab>(() =>
  tabs.value.some(item => item.value === tab.value) ? tab.value : (tabs.value[0]?.value ?? 'images'))
const videoIndex = ref(0)
const currentVideo = computed(() => props.videos[videoIndex.value] ?? props.videos[0])

const current = computed(() => props.images[index.value] ?? props.images[0])
const unavailable = ref(new Set<string>())
let touchStartX = 0

function step(direction: -1 | 1) {
  if (activeTab.value !== 'images') return
  index.value = stepImageIndex(index.value, direction, props.images.length)
}

function onTouchStart(event: TouchEvent) {
  touchStartX = event.touches[0]?.clientX ?? 0
}

function onTouchEnd(event: TouchEvent) {
  if (activeTab.value !== 'images') return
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
    aria-label="Фото, видео и файлы товара"
    @keydown.left.prevent="step(-1)"
    @keydown.right.prevent="step(1)"
  >
    <div class="lightbox" @click.self="open = false">
      <div class="lightbox-bar">
        <div v-if="tabs.length > 1" class="lightbox-tabs" role="tablist" aria-label="Разделы просмотра">
          <button
            v-for="item in tabs"
            :key="item.value"
            type="button"
            role="tab"
            class="lightbox-tab"
            :aria-selected="activeTab === item.value"
            @click="tab = item.value"
          >
            {{ item.label }} <span class="lightbox-tab-count">{{ item.count }}</span>
          </button>
        </div>
        <span v-if="activeTab === 'images' && images.length > 1" class="lightbox-counter" aria-live="polite">
          {{ index + 1 }} / {{ images.length }}
        </span>
        <button type="button" class="lightbox-close" aria-label="Закрыть просмотр" @click="open = false">
          <v-icon icon="mdi-close" size="28" />
        </button>
      </div>

      <div v-if="activeTab === 'videos' && currentVideo" class="lightbox-stage lightbox-stage--video">
        <div class="lightbox-frame lightbox-frame--video">
          <ProductVideo :key="currentVideo.url" :video="currentVideo" />
        </div>
      </div>

      <div v-else-if="activeTab === 'files'" class="lightbox-stage lightbox-stage--files" @click.self="open = false">
        <ul class="lightbox-files">
          <li v-for="document in documents" :key="document.url">
            <a class="lightbox-file" :href="document.url" target="_blank" rel="noopener">
              <v-icon :icon="documentIcon(document.ext)" size="36" aria-hidden="true" />
              <span class="lightbox-file-name">{{ document.name }}</span>
              <span class="lightbox-file-meta">{{ document.ext.toUpperCase() }}<template v-if="document.size !== null"> · {{ formatFileSize(document.size) }}</template></span>
              <v-icon icon="mdi-download" size="22" aria-hidden="true" class="lightbox-file-download" />
            </a>
          </li>
        </ul>
      </div>

      <div v-else class="lightbox-stage" @click.self="open = false" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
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
            :src="variants.src(current.url, 'large')"
            :alt="current.alt"
            draggable="false"
            @error="variants.retry(current.url, 'large') || unavailable.add(current.url)"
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

      <div v-if="activeTab === 'videos' && videos.length > 1" class="lightbox-thumbs" role="group" aria-label="Видео">
        <button
          v-for="(video, thumbIndex) in videos"
          :key="video.url + thumbIndex"
          type="button"
          class="lightbox-thumb lightbox-thumb--video"
          :aria-label="video.title"
          :aria-pressed="thumbIndex === videoIndex"
          @click="videoIndex = thumbIndex"
        >
          <v-icon icon="mdi-play-circle" size="24" aria-hidden="true" />
        </button>
      </div>
      <div v-else-if="activeTab === 'images' && images.length > 1" class="lightbox-thumbs" role="group" aria-label="Миниатюры фотографий">
        <button
          v-for="(image, thumbIndex) in images"
          :key="image.url + thumbIndex"
          type="button"
          class="lightbox-thumb"
          :aria-label="`Фото ${thumbIndex + 1} из ${images.length}`"
          :aria-pressed="thumbIndex === index"
          @click="index = thumbIndex"
        >
          <img
            :src="variants.src(image.url, 'thumb')"
            alt=""
            loading="lazy"
            draggable="false"
            @error="variants.retry(image.url, 'thumb')"
          >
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

.lightbox-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.lightbox-tab {
  min-height: 40px;
  padding: 6px 14px;
  border: 0;
  border-radius: 20px;
  background: rgb(255 255 255 / 10%);
  color: #fff;
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}

.lightbox-tab:hover {
  background: rgb(255 255 255 / 20%);
}

.lightbox-tab[aria-selected='true'] {
  background: rgb(var(--v-theme-primary));
}

.lightbox-tab-count {
  opacity: 0.75;
  font-weight: 500;
}

.lightbox-counter {
  margin-left: 16px;
}

.lightbox-stage.lightbox-stage--video,
.lightbox-stage.lightbox-stage--files {
  grid-template-columns: minmax(0, 1fr);
  padding: 0 clamp(12px, 3vw, 40px) 16px;
}

.lightbox-frame.lightbox-frame--video {
  grid-column: 1;
  width: 100%;
  max-width: 1100px;
  justify-self: center;
}

.lightbox-stage.lightbox-stage--files {
  align-items: start;
  overflow-y: auto;
}

.lightbox-files {
  display: grid;
  gap: 10px;
  width: 100%;
  max-width: 720px;
  margin: 24px auto 0;
  padding: 0;
  list-style: none;
}

.lightbox-file {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  grid-template-areas: 'icon name download' 'icon meta download';
  align-items: center;
  column-gap: 14px;
  padding: 14px 18px;
  border-radius: 12px;
  background: rgb(255 255 255 / 8%);
  color: #fff;
  text-decoration: none;
}

.lightbox-file:hover,
.lightbox-file:focus-visible {
  background: rgb(255 255 255 / 16%);
}

.lightbox-file > .v-icon:first-child {
  grid-area: icon;
}

.lightbox-file-name {
  grid-area: name;
  overflow-wrap: anywhere;
  font-weight: 600;
}

.lightbox-file-meta {
  grid-area: meta;
  color: rgb(255 255 255 / 65%);
  font-size: 0.8125rem;
}

.lightbox-file-download {
  grid-area: download;
}

.lightbox-thumb--video {
  display: grid;
  place-items: center;
  color: #fff;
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

  .lightbox-bar {
    align-items: flex-start;
    padding-left: 12px;
  }

  .lightbox-tab {
    min-height: 36px;
    padding: 4px 12px;
    font-size: 0.875rem;
  }
}
</style>
