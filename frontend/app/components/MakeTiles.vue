<script setup lang="ts">
import type { components } from '~/types/api'
import { formatCount } from '~/utils/format'

const props = defineProps<{
  makes: components['schemas']['MakeList'][]
  limit?: number
}>()

const visibleMakes = computed(() => props.makes.slice(0, props.limit))
const unavailableLogos = ref(new Set<string>())
</script>

<template>
  <ul class="make-tiles">
    <li v-for="make in visibleMakes" :key="make.path">
      <NuxtLink
        :to="make.path"
        :title="make.name + ' — ' + formatCount(make.count, { one: 'товар', few: 'товара', many: 'товаров' })"
        class="make-tile"
      >
        <img
          v-if="make.logo && !unavailableLogos.has(make.logo)"
          :src="make.logo"
          :alt="make.name"
          loading="lazy"
          @error="make.logo && unavailableLogos.add(make.logo)"
        >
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
