<script setup lang="ts">
import type { components } from '~/types/api'
import { formatPrice } from '~/utils/format'

defineProps<{ card: components['schemas']['ProductCard'] }>()
const variants = useImageVariants()
</script>

<template>
  <div class="inline-product">
    <img
      v-if="card.image"
      :src="variants.src(card.image, 'thumb')"
      alt=""
      width="78"
      height="104"
      loading="lazy"
      @error="variants.retry(card.image, 'thumb')"
    >
    <div class="inline-name">
      <NuxtLink :to="card.path">{{ card.name }}</NuxtLink>
      <span>Арт. {{ card.article }} · В наличии</span>
    </div>
    <div class="inline-buy">
      <template v-if="(card.price ?? 0) > 0">
        <strong>{{ formatPrice(card.price) }}</strong>
        <AddToCartButton :item="card.cart_item" />
      </template>
      <v-btn v-else :to="card.path" color="primary" variant="tonal">Узнать цену</v-btn>
    </div>
  </div>
</template>

<style scoped>
/* Пунктир — «линия реза», как в логотипе и характеристиках товара. */
.inline-product {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 14px;
  padding: 14px;
  border: 1.5px dashed rgb(var(--v-theme-primary));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.inline-product img {
  display: block;
  border-radius: 10px;
  background: rgb(var(--v-theme-chip));
  object-fit: cover;
}

.inline-name {
  display: grid;
  flex: 1 1 170px;
  gap: 5px;
  min-width: 0;
}

.inline-name a {
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.9375rem;
  font-weight: 600;
  line-height: 1.4;
  text-decoration: none;
}

.inline-name a:hover,
.inline-name a:focus-visible {
  color: rgb(var(--v-theme-primary-darken));
  text-decoration: underline;
}

.inline-name span {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
  line-height: 1.4;
}

.inline-buy {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.inline-buy strong {
  font-size: 1.25rem;
  font-weight: 800;
  white-space: nowrap;
}

.inline-buy :deep(.v-btn) {
  min-width: 128px;
  min-height: 44px;
  border-radius: 10px;
  font-size: 0.875rem;
  font-weight: 700;
}

@media (width < 600px) {
  .inline-buy {
    width: 100%;
  }
}
</style>
