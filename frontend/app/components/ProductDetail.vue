<script setup lang="ts">
import type { components } from '~/types/api'
import { formatPrice, formatProductionTime } from '~/utils/format'
import { productBreadcrumbs, productPageHead, videoInstructionUrl } from '~/utils/productDetail'

const props = defineProps<{
  detail: components['schemas']['ProductDetail'] | components['schemas']['LinkDetail']
}>()

const { public: { siteUrl } } = useRuntimeConfig()
const breadcrumbs = computed(() => productBreadcrumbs(props.detail))
const currentGeneration = computed(() => props.detail.vehicle?.generation.path)
const videoUrl = computed(() => videoInstructionUrl(props.detail.video_url))
const activeTab = ref('description')
const tabsId = useId()

useHead(() => productPageHead(props.detail, siteUrl))
</script>

<template>
  <article class="product-detail">
    <Breadcrumbs :items="breadcrumbs" />
    <h1 class="product-heading">{{ detail.name }}</h1>
    <p class="product-article">Артикул {{ detail.article }}</p>

    <div class="product-overview">
      <ProductGallery :images="detail.images" />

      <div class="product-summary">
        <p class="product-price">{{ formatPrice(detail.price) }}</p>
        <p class="product-production">
          <span>{{ formatProductionTime(detail.production_time) }}</span>
        </p>

        <AddToCartButton
          :key="detail.path"
          :item="detail.cart_item"
          :disabled="(detail.price ?? 0) <= 0"
          class="product-order"
        />

        <section v-if="detail.vehicles.length" class="product-fits">
          <h2>Этот комплект подходит также к:</h2>
          <ul>
            <li v-for="vehicle in detail.vehicles" :key="vehicle.path">
              <span v-if="vehicle.path === currentGeneration" class="vehicle-row vehicle-current" aria-current="true">
                {{ vehicle.title }} <small>вы здесь</small>
              </span>
              <NuxtLink v-else :to="vehicle.path" class="vehicle-row">
                {{ vehicle.title }} <v-icon icon="mdi-arrow-right" size="16" aria-hidden="true" />
              </NuxtLink>
            </li>
          </ul>
        </section>
      </div>
    </div>

    <v-tabs v-model="activeTab" class="product-tabs" color="primary-darken" aria-label="Информация о товаре">
      <v-tab :id="`${tabsId}-description`" :aria-controls="`${tabsId}-description-panel`" value="description">
        Описание
      </v-tab>
      <v-tab :id="`${tabsId}-attributes`" :aria-controls="`${tabsId}-attributes-panel`" value="attributes">
        Характеристики
      </v-tab>
      <v-tab v-if="videoUrl" :id="`${tabsId}-video`" :aria-controls="`${tabsId}-video-panel`" value="video">
        Видеоинструкция
      </v-tab>

      <template #window>
        <v-tabs-window-item
          :id="`${tabsId}-description-panel`"
          :aria-labelledby="`${tabsId}-description`"
          role="tabpanel"
          tabindex="0"
          value="description"
          eager
        >
          <p v-if="detail.description" class="product-description">{{ detail.description }}</p>
          <p v-else class="text-muted">Описание пока не добавлено.</p>
        </v-tabs-window-item>

        <v-tabs-window-item
          :id="`${tabsId}-attributes-panel`"
          :aria-labelledby="`${tabsId}-attributes`"
          role="tabpanel"
          tabindex="0"
          value="attributes"
          eager
        >
          <dl v-if="detail.zones.length || detail.vehicle || detail.attributes.length" class="product-attributes">
            <div v-if="detail.zones.length">
              <dt>Зоны оклейки</dt>
              <dd>{{ detail.zones.map(zone => zone.name).join(', ') }}</dd>
            </div>
            <div v-if="detail.vehicle">
              <dt>Автомобиль</dt>
              <dd>{{ detail.vehicle.make.name }} {{ detail.vehicle.model.name }} {{ detail.vehicle.generation.title }}</dd>
            </div>
            <div v-for="(attribute, index) in detail.attributes" :key="index">
              <dt>{{ attribute.name }}</dt>
              <dd>{{ attribute.value }}</dd>
            </div>
          </dl>
          <p v-else class="text-muted">Характеристики пока не добавлены.</p>
        </v-tabs-window-item>

        <v-tabs-window-item
          v-if="videoUrl"
          :id="`${tabsId}-video-panel`"
          :aria-labelledby="`${tabsId}-video`"
          role="tabpanel"
          value="video"
          eager
        >
          <a class="video-link" :href="videoUrl" target="_blank" rel="noopener noreferrer">
            Смотреть видео в новой вкладке
            <v-icon icon="mdi-open-in-new" size="16" aria-hidden="true" />
          </a>
        </v-tabs-window-item>
      </template>
    </v-tabs>
  </article>
</template>

<style scoped>
.product-detail {
  overflow-wrap: anywhere;
}

.product-heading {
  margin: 12px 0 6px;
  font-size: clamp(1.5rem, 3vw, 2rem);
  font-weight: 750;
  line-height: 1.25;
}

.product-article {
  margin-bottom: 16px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.product-overview {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr);
  align-items: start;
  gap: clamp(14px, 2.4vw, 28px);
}

.product-summary {
  padding: clamp(16px, 2vw, 22px);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.product-price {
  font-size: clamp(1.5rem, 3vw, 1.875rem);
  font-weight: 800;
  line-height: 1.2;
}

.product-production {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 8px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
  font-weight: 600;
}

.product-production::before {
  flex: 0 0 8px;
  height: 8px;
  border-radius: 50%;
  background: #349762;
  content: '';
}

.product-order {
  max-width: 220px;
  margin-top: 16px;
}

.product-fits {
  margin-top: 16px;
  padding-top: 14px;
  border-top: 1px solid rgb(var(--v-border-color));
}

.product-fits h2 {
  margin-bottom: 8px;
  font-size: 1rem;
  font-weight: 700;
}

.product-fits ul {
  display: grid;
  gap: 4px;
  padding: 0;
  list-style: none;
}

.vehicle-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  min-height: 40px;
  padding: 6px 10px;
  border-radius: 8px;
  color: inherit;
  font-size: 0.875rem;
  text-decoration: none;
}

.vehicle-current,
.vehicle-row:hover,
.vehicle-row:focus-visible {
  background: rgba(var(--v-theme-primary), 0.1);
  color: rgb(var(--v-theme-primary-darken));
}

.vehicle-current small {
  flex-shrink: 0;
  font-weight: 600;
  white-space: nowrap;
}

.product-tabs {
  margin-block: 26px 16px;
  border-bottom: 1px solid rgb(var(--v-border-color));
}

.product-tabs :deep(.v-tab) {
  letter-spacing: normal;
  text-transform: none;
}

.product-description {
  max-width: 76ch;
  line-height: 1.65;
  white-space: pre-wrap;
}

.product-attributes {
  max-width: 640px;
}

.product-attributes > div {
  display: grid;
  grid-template-columns: minmax(0, 2fr) minmax(0, 3fr);
  gap: 12px;
  padding-block: 8px;
  border-bottom: 1px dashed rgb(var(--v-border-color));
}

.product-attributes dt {
  color: rgb(var(--v-theme-muted));
}

.product-attributes dd {
  margin: 0;
  white-space: pre-wrap;
}

.video-link {
  color: rgb(var(--v-theme-primary-darken));
  text-underline-offset: 3px;
}

@media (max-width: 767px) {
  .product-overview {
    grid-template-columns: minmax(0, 1fr);
  }

  .product-tabs :deep(.v-tab) {
    min-width: 0;
    padding-inline: 8px;
    font-size: 0.8125rem;
  }
}
</style>
