<script setup lang="ts">
import type { components } from '~/types/api'

defineProps<{ video: components['schemas']['ProductVideo'] }>()
</script>

<template>
  <div class="product-video">
    <iframe
      v-if="video.kind === 'embed' && video.src"
      :src="video.src"
      :title="`${video.title} — ${video.provider}`"
      loading="lazy"
      allow="autoplay; encrypted-media; fullscreen; picture-in-picture; clipboard-write; screen-wake-lock"
      allowfullscreen
      referrerpolicy="strict-origin-when-cross-origin"
    />

    <video
      v-else-if="video.kind === 'file' && video.src"
      :src="video.src"
      controls
      playsinline
      preload="metadata"
    >
      <a :href="video.src">Скачать видео</a>
    </video>

    <a v-else class="video-link" :href="video.url" target="_blank" rel="noopener noreferrer">
      <span class="video-link-play" aria-hidden="true">
        <v-icon icon="mdi-play" size="40" />
      </span>
      <span class="font-weight-bold">{{ video.title }}</span>
      <span class="video-link-provider">
        Смотреть на сайте {{ video.provider }}
        <v-icon icon="mdi-open-in-new" size="16" aria-hidden="true" />
      </span>
    </a>
  </div>
</template>

<style scoped>
.product-video {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  background: #000;
}

/* Плеер прижат к рамке галереи: вертикальный ролик вписывается, а не растягивает её. */
.product-video iframe,
.product-video video {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  border: 0;
  object-fit: contain;
}

.video-link {
  display: grid;
  justify-items: center;
  gap: 8px;
  color: #fff;
  text-align: center;
  text-decoration: none;
}

.video-link-play {
  display: grid;
  width: 76px;
  height: 76px;
  place-items: center;
  border-radius: 50%;
  background: rgb(var(--v-theme-primary));
  transition: transform 0.15s;
}

.video-link:hover .video-link-play,
.video-link:focus-visible .video-link-play {
  transform: scale(1.08);
}

.video-link-provider {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: rgb(255 255 255 / 75%);
  font-size: 0.875rem;
}
</style>
