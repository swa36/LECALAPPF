<script setup lang="ts">
import type { components } from '~/types/api'
import { formatPrice } from '~/utils/format'

defineProps<{ card: components['schemas']['Card'] }>()

const unavailableImage = ref<string | null>(null)
</script>

<template>
  <article class="product-card">
    <NuxtLink :to="card.path" class="product-link">
      <div class="product-photo">
        <img
          v-if="card.image && card.image !== unavailableImage"
          :src="card.image"
          alt=""
          loading="lazy"
          @error="unavailableImage = card.image"
        >
        <v-icon v-else icon="mdi-car-side" size="64" aria-hidden="true" />
      </div>
      <div class="product-name">{{ card.name }}</div>
      <div class="product-meta">Арт. {{ card.article }}</div>
      <div v-if="card.kind === 'link'" class="product-meta">{{ card.vehicle.title }}</div>
      <div class="product-price">{{ formatPrice(card.price) }}</div>
    </NuxtLink>
    <AddToCartButton :item="card.cart_item" :disabled="(card.price ?? 0) <= 0" />
  </article>
</template>

<style scoped>
.product-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  height: 100%;
  padding: clamp(8px, 2vw, 12px);
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  overflow-wrap: anywhere;
}

.product-card:hover,
.product-card:focus-within {
  border-color: rgb(var(--v-theme-primary));
}

.product-link {
  display: flex;
  flex: 1;
  flex-direction: column;
  color: inherit;
  text-decoration: none;
}

.product-photo {
  display: grid;
  height: clamp(122px, 19vw, 170px);
  overflow: hidden;
  place-items: center;
  border-radius: 10px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-muted));
}

.product-photo img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

.product-name {
  display: -webkit-box;
  overflow: hidden;
  min-height: 4.2em;
  margin: 10px 0 6px;
  font-size: 0.875rem;
  font-weight: 600;
  line-height: 1.4;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.product-meta {
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
}

.product-price {
  margin-top: auto;
  padding-top: 10px;
  font-size: clamp(0.9375rem, 2.4vw, 1.125rem);
  font-weight: 800;
}
</style>
