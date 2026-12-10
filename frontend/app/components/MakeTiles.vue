<script setup lang="ts">
import type { components } from '~/types/api'
import { formatCount } from '~/utils/format'
import { makeTileImage } from '~/utils/makeTile'

const props = defineProps<{
  makes: components['schemas']['MakeList'][]
  limit?: number
}>()

const visibleMakes = computed(() => props.makes.slice(0, props.limit))
// Картинки, которые не загрузились: плитка переходит к следующему варианту.
const unavailable = ref(new Set<string>())
const tiles = computed(() => visibleMakes.value.map(make => ({ make, image: makeTileImage(make, unavailable.value) })))
</script>

<template>
  <ul class="make-tiles">
    <li v-for="{ make, image } in tiles" :key="make.path">
      <NuxtLink
        :to="make.path"
        :title="make.name + ' — ' + formatCount(make.count, { one: 'товар', few: 'товара', many: 'товаров' })"
        :class="['make-tile', { 'make-tile--photo': image?.kind === 'photo' }]"
      >
        <template v-if="image">
          <img
            :key="image.src"
            :src="image.src"
            :alt="image.kind === 'logo' ? make.name : ''"
            loading="lazy"
            @error="unavailable.add(image.src)"
          >
          <span v-if="image.kind === 'photo'" class="make-tile-caption">{{ make.name }}</span>
        </template>
        <span v-else>{{ make.name }}</span>
      </NuxtLink>
    </li>
  </ul>
</template>

<style scoped>
.make-tiles {
  display: grid;
  grid-template-columns: repeat(10, minmax(0, 1fr));
  gap: 10px;
  padding: 0;
  list-style: none;
}

.make-tile {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
  min-height: 64px;
  padding: 6px;
  border: 2px solid transparent;
  border-radius: 10px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.8125rem;
  font-weight: 700;
  text-align: center;
  text-decoration: none;
  overflow-wrap: break-word;
  hyphens: auto;
}

.make-tile:hover,
.make-tile:focus-visible {
  border-color: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-primary-darken));
}

.make-tile img {
  max-width: 100%;
  height: 40px;
  object-fit: contain;
}

/* Фото машины вместо логотипа: на всю плитку, название поверх снизу. */
.make-tile--photo {
  position: relative;
  padding: 0;
  overflow: hidden;
}

.make-tile.make-tile--photo img {
  position: absolute;
  inset: 0;
  width: 100%;
  max-width: none;
  height: 100%;
  object-fit: cover;
}

.make-tile-caption {
  position: absolute;
  inset: auto 0 0;
  padding: 10px 4px 3px;
  background: linear-gradient(transparent, rgb(0 0 0 / 0.65));
  color: #fff;
  font-size: 0.75rem;
  line-height: 1.2;
}

@media (max-width: 1000px) {
  .make-tiles {
    grid-template-columns: repeat(6, minmax(0, 1fr));
  }
}

@media (max-width: 650px) {
  .make-tiles {
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 8px;
  }
}

@media (max-width: 360px) {
  .make-tiles {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
</style>
