<script setup lang="ts">
import type { RouteLocationRaw } from 'vue-router'
import type { components } from '~/types/api'

const props = withDefaults(
  defineProps<{
    listing: { results: components['schemas']['Card'][]; page: number; pages: number }
    pageTo?: (page: number) => RouteLocationRaw
    compact?: boolean
    eagerCount?: number
  }>(),
  { eagerCount: 2 },
)
const emit = defineEmits<{ 'page-navigated': [] }>()
const router = useRouter()
const directions = [{ slot: 'prev', offset: -1 }, { slot: 'next', offset: 1 }] as const
const paginationButton = { density: 'comfortable', size: 'small', rounded: 'lg', variant: 'text' } as const

async function followPage(event: MouseEvent, navigate: (event: MouseEvent) => Promise<unknown>) {
  const failure = await navigate(event)
  if (event.defaultPrevented && !failure) emit('page-navigated')
}

async function navigatePage(page: number) {
  if (!props.pageTo) return
  const failure = await router.push(props.pageTo(page))
  if (!failure) emit('page-navigated')
}
</script>

<template>
  <ul v-if="listing.results.length" class="product-grid" :class="{ 'product-grid-compact': compact }">
    <li v-for="(card, index) in listing.results" :key="card.path">
      <ProductCard :card="card" :eager="index < eagerCount" />
    </li>
  </ul>
  <div v-else-if="$slots.empty" class="list-empty">
    <slot name="empty" />
  </div>
  <v-pagination
    v-if="pageTo && listing.pages > 1"
    :model-value="listing.page"
    :length="listing.pages"
    :total-visible="5"
    class="list-pagination mt-4"
    density="comfortable"
    size="small"
    rounded="lg"
    active-color="primary"
    @update:model-value="navigatePage"
  >
    <template #item="{ key, isActive, page, props: buttonProps }">
      <NuxtLink v-if="typeof key === 'number'" :to="pageTo?.(key)" no-prefetch custom v-slot="{ href, navigate }">
        <v-btn
          :ref="buttonProps.ref"
          v-bind="paginationButton"
          tag="a"
          :href="href ?? undefined"
          icon
          :color="buttonProps.color"
          :aria-label="buttonProps['aria-label']"
          :aria-current="isActive ? 'page' : undefined"
          @click="followPage($event, navigate)"
        >
          {{ page }}
        </v-btn>
      </NuxtLink>
      <v-btn v-else v-bind="paginationButton" icon disabled aria-hidden="true">{{ page }}</v-btn>
    </template>
    <template v-for="{ slot, offset } in directions" #[slot]="control">
      <NuxtLink
        v-if="!control.disabled"
        :to="pageTo?.(listing.page + offset)"
        no-prefetch
        custom
        v-slot="{ href, navigate }"
      >
        <v-btn
          v-bind="paginationButton"
          tag="a"
          :href="href ?? undefined"
          :icon="control.icon"
          :aria-label="control['aria-label']"
          @click="followPage($event, navigate)"
        />
      </NuxtLink>
      <v-btn
        v-else
        v-bind="paginationButton"
        :icon="control.icon"
        :aria-label="control['aria-label']"
        disabled
      />
    </template>
  </v-pagination>
</template>

<style scoped>
.product-grid {
  --grid-gap: 16px;
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--grid-gap);
  padding: 0;
  list-style: none;
}

.product-grid-compact {
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

/* Строки карточек делят общие дорожки (фото / описание+цена / поколения / кнопка),
   чтобы цены стояли на одном уровне независимо от «Выбрать поколение» и высоты мета-строк. */
@supports (grid-template-rows: subgrid) {
  .product-grid {
    row-gap: 0;
    margin-bottom: calc(var(--grid-gap) * -1);
  }

  .product-grid > li {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    grid-row: span 4;
    grid-template-rows: subgrid;
    margin-bottom: var(--grid-gap);
  }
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
    --grid-gap: 10px;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 350px) {
  .product-grid {
    grid-template-columns: 1fr;
  }
}
</style>
