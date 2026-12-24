<script setup lang="ts">
import type { components } from '~/types/api'
import { sectionId, type BlogBlock } from '~/utils/blog'

const props = defineProps<{ blocks: BlogBlock[], products: components['schemas']['BlogProduct'][] }>()

const cards = computed(() => new Map(props.products.map(({ id, card }) => [id, card])))
const photos = computed(() => props.blocks.flatMap(block => block.photo ? [block.photo] : []))
const images = computed(() => photos.value.map(({ image, caption }) => ({ url: image.url, alt: caption })))
const lightbox = ref(false)
const lightboxIndex = ref(0)

function openPhoto(photo: components['schemas']['BlogPhoto']) {
  lightboxIndex.value = photos.value.indexOf(photo)
  lightbox.value = true
}
</script>

<template>
  <div class="article-body">
    <template v-for="(block, index) in blocks" :key="block.id">
      <!-- eslint-disable-next-line vue/no-v-html -- сервер оставляет только a, b, i и br -->
      <p v-if="block.type === 'paragraph'" v-html="block.text" />
      <component :is="block.level === 3 ? 'h3' : 'h2'" v-else-if="block.type === 'header'" :id="sectionId(block)">
        {{ block.text }}
      </component>
      <component
        :is="block.ordered ? 'ol' : 'ul'"
        v-else-if="block.type === 'list'"
        :start="block.ordered ? block.start : undefined"
      >
        <li v-for="(item, position) in block.items" :key="position" v-html="item" />
      </component>
      <figure v-else-if="block.photo">
        <button type="button" aria-label="Открыть фото" @click="openPhoto(block.photo)">
          <BlogPhoto :image="block.photo.image" :alt="block.photo.caption" preset="large" />
        </button>
        <figcaption v-if="block.photo.caption">{{ block.photo.caption }}</figcaption>
      </figure>
      <div v-else-if="block.video" class="article-video">
        <ProductVideo :video="block.video" />
      </div>
      <BlogInlineProduct v-else-if="cards.has(block.product ?? 0)" :card="cards.get(block.product!)!" />
      <div v-else-if="block.type === 'warning'" class="article-warning">
        <v-icon icon="mdi-alert-outline" size="22" aria-hidden="true" />
        <p>{{ block.text }}</p>
      </div>
      <slot v-if="index === 0" name="after-lead" />
    </template>

    <ImageLightbox v-if="images.length" v-model="lightbox" v-model:index="lightboxIndex" :images="images" />
  </div>
</template>

<style scoped>
.article-body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 22px;
  font-size: 1.0625rem;
  line-height: 1.7;
  overflow-wrap: anywhere;
}

.article-body p {
  margin: 0;
}

.article-body h2,
.article-body h3 {
  margin-top: 6px;
  font-size: 1.4375rem;
  font-weight: 800;
  line-height: 1.3;
  scroll-margin-top: calc(var(--app-header-height, 114px) + 16px);
}

.article-body h3 {
  font-size: 1.1875rem;
}

.article-body ul,
.article-body ol {
  padding-left: 24px;
  margin: 0;
}

.article-body li + li {
  margin-top: 4px;
}

.article-body :is(p, li) :deep(a) {
  color: rgb(var(--v-theme-primary-darken));
}

.article-body figure {
  display: grid;
  gap: 8px;
  margin: 0;
}

.article-body figure button {
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  cursor: zoom-in;
}

.article-body figure button:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

.article-body figure img {
  display: block;
  width: 100%;
  height: auto;
  max-height: 80vh;
  object-fit: contain;
}

.article-body figcaption {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
  line-height: 1.5;
}

.article-video {
  position: relative;
  overflow: hidden;
  border-radius: 14px;
  aspect-ratio: 16 / 9;
}

.article-warning {
  display: flex;
  gap: 12px;
  padding: 14px 16px;
  border-radius: 14px;
  background: rgba(var(--v-theme-primary), 0.12);
  font-size: 0.9375rem;
  line-height: 1.6;
}

.article-warning .v-icon {
  flex: none;
  margin-top: 1px;
  color: rgb(var(--v-theme-primary-darken));
}

@media (width < 768px) {
  .article-body {
    gap: 18px;
    font-size: 1rem;
  }

  .article-body h2 {
    font-size: 1.25rem;
  }

  .article-body h3 {
    font-size: 1.125rem;
  }
}
</style>
