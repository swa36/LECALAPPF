<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { pageErrorTitles } from '~/utils/apiError'
import { categorySlugPath } from '~/utils/categoryPath'

const category = categorySlugPath(useRoute().params.path)
if (!category) throw createError({ statusCode: 404, message: pageErrorTitles[404], fatal: true })

const apiPath = `/api/v1/categories/${category}/`
const page = await useApiPage<components['schemas']['CategoryDetail']>(apiPath, apiPath, { paginated: true })
const crumbs = computed(() => [
  { name: 'Каталог', path: '/catalog/' },
  ...(page.value?.breadcrumbs ?? []),
])
</script>

<template>
  <div v-if="page">
    <Breadcrumbs :items="crumbs" />
    <h1 class="text-h5 font-weight-bold text-break mt-3">{{ page.name }}</h1>

    <ProductList :base="{ category }">
      <template v-if="page.children.length" #filters>
        <nav aria-labelledby="subcategories-title">
          <h2 id="subcategories-title" class="text-body-2 font-weight-bold mb-2">Подкатегории</h2>
          <div class="d-flex flex-wrap ga-2">
            <v-chip
              v-for="child in page.children"
              :key="child.path"
              :to="child.path"
              variant="tonal"
              color="primary-darken"
              class="subcategory-chip"
            >
              {{ child.name }} ({{ child.count }})
            </v-chip>
          </div>
        </nav>
      </template>
    </ProductList>
  </div>
</template>

<style scoped>
.subcategory-chip {
  height: auto;
  min-height: 32px;
  padding-block: 4px;
  white-space: normal;
  overflow-wrap: anywhere;
}

.subcategory-chip :deep(.v-chip__content) {
  min-width: 0;
}
</style>
