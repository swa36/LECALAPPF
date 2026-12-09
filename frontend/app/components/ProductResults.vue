<script setup lang="ts">
import type { components } from '~/types/api'

defineProps<{
  listing: { results: components['schemas']['Card'][]; page: number; pages: number }
  compact?: boolean
}>()

defineEmits<{ 'update:page': [page: number] }>()
</script>

<template>
  <ul v-if="listing.results.length" class="product-grid" :class="{ 'product-grid-compact': compact }">
    <li v-for="card in listing.results" :key="card.path">
      <ProductCard :card="card" />
    </li>
  </ul>
  <div v-else-if="$slots.empty" class="list-empty">
    <slot name="empty" />
  </div>
  <v-pagination
    v-if="listing.pages > 1"
    :model-value="listing.page"
    :length="listing.pages"
    :total-visible="5"
    class="list-pagination mt-4"
    density="comfortable"
    size="small"
    rounded="lg"
    active-color="primary"
    @update:model-value="$emit('update:page', $event)"
  />
</template>

<style scoped>
.product-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  padding: 0;
  list-style: none;
}

.product-grid-compact {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.list-empty {
  padding: 16px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.list-empty :deep(a) {
  display: inline-block;
  margin-top: 4px;
  color: rgb(var(--v-theme-primary-darken));
}

.list-pagination :deep(.v-pagination__list) {
  flex-wrap: wrap;
}

@media (max-width: 959px) {
  .product-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 660px) {
  .product-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}

@media (max-width: 350px) {
  .product-grid {
    grid-template-columns: 1fr;
  }
}
</style>
