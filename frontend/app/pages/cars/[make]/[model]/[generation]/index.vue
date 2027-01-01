<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { slugSegment } from '~/utils/routeSlug'

const { params } = useRoute()
const make = slugSegment(params.make)
const model = slugSegment(params.model)
const generation = slugSegment(params.generation)
const apiPath = '/api/v1/cars/' + [make, model, generation].join('/') + '/'
const page = await useApiPage<components['schemas']['GenerationDetail']>(apiPath, apiPath, { paginated: true })

const crumbs = computed(() => [
  { name: 'Подбор по авто', path: '/cars/' },
  ...(page.value?.breadcrumbs ?? []),
])

const { public: { siteUrl } } = useRuntimeConfig()
useHead(() => ({
  script: page.value ? jsonLdScripts([breadcrumbJsonLd(crumbs.value, siteUrl)]) : [],
}))
const vehicleTitle = computed(() => {
  if (!page.value) return ''

  const parentNames = page.value.breadcrumbs.slice(0, -1).map(crumb => crumb.name)
  return [...parentNames, page.value.title].join(' ')
})
const photo = computed(() => page.value?.images[0])
const unavailableImage = ref<string>()
const variants = useImageVariants()
</script>

<template>
  <div v-if="page">
    <Breadcrumbs :items="crumbs" />
    <h1 class="text-h5 font-weight-bold mt-3 mb-4">Лекала PPF для {{ vehicleTitle }}</h1>

    <div class="selected-car">
      <div class="selected-car-photo">
        <img
          v-if="photo && photo !== unavailableImage"
          :src="variants.src(photo, 'card')"
          fetchpriority="high"
          alt=""
          @error="variants.retry(photo, 'card') || (unavailableImage = photo)"
        >
        <v-icon v-else icon="mdi-car-side" size="52" aria-hidden="true" />
      </div>
      <div class="selected-car-details">
        <div class="text-muted text-caption">Ваш автомобиль</div>
        <strong>{{ vehicleTitle }}</strong>
      </div>
      <NuxtLink class="selected-car-link" to="/cars/">Сменить авто</NuxtLink>
    </div>

    <ProductList :base="{ make, model, generation }" />
  </div>
</template>

<style scoped>
.selected-car {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 16px;
  padding: 10px 14px;
  border: 1px solid rgb(var(--v-theme-primary));
  border-radius: 12px;
  background: rgba(var(--v-theme-primary), 0.1);
}

.selected-car-photo {
  display: grid;
  width: 110px;
  height: 64px;
  place-items: center;
  color: rgb(var(--v-theme-primary-darken));
}

.selected-car-photo img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

.selected-car-details {
  flex: 1 1 160px;
  overflow-wrap: anywhere;
}

.selected-car-link {
  margin-left: auto;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 600;
}

@media (max-width: 420px) {
  .selected-car-photo {
    width: 76px;
  }
}
</style>
