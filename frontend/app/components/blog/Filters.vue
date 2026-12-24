<script setup lang="ts">
import type { components } from '~/types/api'
import { BLOG_PATH, type FeedFilter, toggleFilter } from '~/utils/blog'

type Facet = components['schemas']['BlogFacet']

const props = defineProps<{ makes: Facet[], categories: Facet[], filter: FeedFilter }>()

const MAKES_LIMIT = 8
const expanded = ref(false)
const rows = computed(() => [
  { key: 'make' as const, label: 'Авто', facets: props.makes },
  { key: 'category' as const, label: 'Что клеим', facets: props.categories },
].filter(row => row.facets.length))

function visible(key: keyof FeedFilter, facets: Facet[]) {
  if (key !== 'make' || expanded.value || facets.length <= MAKES_LIMIT + 1) return facets
  // Выбранная марка на виду, даже если статей о ней мало.
  return facets.filter((facet, index) => index < MAKES_LIMIT || facet.slug === props.filter.make)
}
</script>

<template>
  <nav v-if="rows.length" class="filters" aria-label="Отбор статей">
    <div v-for="{ key, label, facets } in rows" :key="key" class="filter-row">
      <strong :id="`blog-filter-${key}`">{{ label }}</strong>
      <ul :aria-labelledby="`blog-filter-${key}`">
        <li v-for="facet in visible(key, facets)" :key="facet.slug">
          <NuxtLink
            :to="{ path: BLOG_PATH, query: toggleFilter(filter, key, facet.slug) }"
            class="filter-chip"
            :class="{ active: filter[key] === facet.slug }"
            :aria-current="filter[key] === facet.slug || undefined"
            no-prefetch
            rel="nofollow"
          >
            {{ facet.name }} <span>{{ facet.count }}</span>
          </NuxtLink>
        </li>
        <li v-if="visible(key, facets).length < facets.length">
          <button type="button" class="filter-more" @click="expanded = true">Все марки</button>
        </li>
      </ul>
    </div>
  </nav>
</template>

<style scoped>
.filters {
  display: grid;
  gap: 14px;
  padding: clamp(14px, 2vw, 18px);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.filter-row {
  display: grid;
  grid-template-columns: 110px minmax(0, 1fr);
  gap: 14px;
  align-items: baseline;
}

.filter-row strong {
  font-size: 0.875rem;
}

.filter-row ul {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 0;
  list-style: none;
}

.filter-chip {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  min-height: 38px;
  padding: 0 14px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 20px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.8125rem;
  font-weight: 600;
  text-decoration: none;
}

.filter-chip span {
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
  font-weight: 500;
}

.filter-chip:hover {
  border-color: rgb(var(--v-theme-primary));
}

.filter-chip.active,
.filter-chip.active span {
  border-color: #365edc;
  background: #365edc;
  color: #fff;
}

.filter-more {
  min-height: 38px;
  padding: 0 8px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.8125rem;
  font-weight: 700;
}

.filter-chip:focus-visible,
.filter-more:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

@media (width < 768px) {
  .filter-row {
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
  }
}
</style>
