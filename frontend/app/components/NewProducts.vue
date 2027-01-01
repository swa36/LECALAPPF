<script setup lang="ts">
import { useStorefrontApi } from '~/composables/useStorefrontApi'
import type { components } from '~/types/api'
import { newProductsQuery } from '~/utils/home'

type ProductList = components['schemas']['ProductList']

const props = defineProps<{ initial: ProductList }>()
const api = useStorefrontApi()
const listing = shallowRef(props.initial)
const loading = ref(false)
const loadError = ref(false)
const hasMore = computed(() => listing.value.page < listing.value.pages)

async function loadMore() {
  if (loading.value || !hasMore.value) return

  loading.value = true
  loadError.value = false
  try {
    const current = listing.value
    const next = await api.get<ProductList>('/api/v1/products/', newProductsQuery(current.page + 1))
    const paths = new Set(current.results.map(card => card.path))
    listing.value = {
      ...next,
      results: [...current.results, ...next.results.filter(card => !paths.has(card.path))],
    }
  } catch {
    loadError.value = true
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section aria-labelledby="home-new-products-title">
    <h2 id="home-new-products-title">Новинки</h2>
    <ProductResults :listing="listing" :eager-count="0" />
    <p v-if="loadError" class="new-products-error" role="alert">Не удалось загрузить товары</p>
    <div class="new-products-actions">
      <v-btn
        v-if="hasMore"
        type="button"
        color="primary"
        rounded="lg"
        variant="outlined"
        :loading="loading"
        @click="loadMore"
      >
        {{ loadError ? 'Повторить' : 'Показать ещё' }}
      </v-btn>
      <NuxtLink to="/catalog/" class="new-products-catalog">
        Весь каталог <span aria-hidden="true">→</span>
      </NuxtLink>
    </div>
  </section>
</template>

<style scoped>
.new-products-actions {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: center;
  gap: 8px 20px;
  margin-top: 12px;
}

.new-products-catalog {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 700;
  text-decoration: none;
}

.new-products-catalog:hover,
.new-products-catalog:focus-visible {
  text-decoration: underline;
}

.new-products-error {
  margin-top: 12px;
  text-align: center;
}
</style>
