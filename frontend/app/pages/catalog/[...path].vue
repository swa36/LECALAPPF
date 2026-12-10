<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { pageErrorTitles } from '~/utils/apiError'
import { categorySlugPath } from '~/utils/categoryPath'
import { needsSubcategoriesToggle, sortSubcategories, subcategoryHidden } from '~/utils/subcategories'

const category = categorySlugPath(useRoute().params.path)
if (!category) throw createError({ statusCode: 404, message: pageErrorTitles[404], fatal: true })

const apiPath = `/api/v1/categories/${category}/`
const page = await useApiPage<components['schemas']['CategoryDetail']>(apiPath, apiPath, { paginated: true })
const crumbs = computed(() => [
  { name: 'Каталог', path: '/catalog/' },
  ...(page.value?.breadcrumbs ?? []),
])

const { public: { siteUrl } } = useRuntimeConfig()
useHead(() => ({
  script: page.value ? jsonLdScripts([breadcrumbJsonLd(crumbs.value, siteUrl)]) : [],
}))

const subcategories = computed(() => sortSubcategories(page.value?.children ?? []))
const subcategoriesExpanded = ref(false)
watch(() => page.value?.path, () => { subcategoriesExpanded.value = false })
</script>

<template>
  <div v-if="page">
    <Breadcrumbs :items="crumbs" />
    <h1 class="text-h5 font-weight-bold text-break mt-3">{{ page.name }}</h1>

    <nav v-if="subcategories.length" class="subcategories mt-4" aria-label="Подкатегории">
      <div id="subcategories-list" class="subcategories-grid">
        <NuxtLink
          v-for="(child, index) in subcategories"
          :key="child.path"
          :to="child.path"
          class="subcategory-link"
          :class="{ 'subcategory-link--hidden': subcategoryHidden(index, subcategoriesExpanded) }"
        >
          {{ child.name }}<span class="subcategory-count">{{ child.count }}</span>
        </NuxtLink>
      </div>
      <button
        v-if="needsSubcategoriesToggle(subcategories.length)"
        type="button"
        class="subcategories-toggle mt-3"
        aria-controls="subcategories-list"
        :aria-expanded="subcategoriesExpanded"
        @click="subcategoriesExpanded = !subcategoriesExpanded"
      >
        {{ subcategoriesExpanded ? 'Скрыть' : `Показать все ${subcategories.length}` }}
      </button>
    </nav>

    <ProductList :base="{ category }" />
  </div>
</template>

<style scoped>
.subcategories {
  margin-bottom: 20px;
  padding: 16px 20px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.subcategories-grid {
  columns: 5 180px;
  column-gap: 24px;
}

.subcategory-link {
  display: flex;
  gap: 6px;
  align-items: baseline;
  break-inside: avoid;
  padding-block: 3px;
  overflow: hidden;
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.875rem;
  line-height: 1.5;
  text-decoration: none;
}

.subcategory-link:hover,
.subcategory-link:focus-visible {
  color: rgb(var(--v-theme-primary));
}

.subcategory-link--hidden {
  display: none;
}

.subcategory-count {
  flex: none;
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
}

.subcategories-toggle {
  padding: 0;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary));
  font-size: 0.875rem;
  font-weight: 600;
  cursor: pointer;
}

.subcategories-toggle:hover {
  text-decoration: underline;
}

@media (max-width: 660px) {
  .subcategories {
    padding: 12px 14px;
  }

  .subcategories-grid {
    columns: 2;
    column-gap: 12px;
  }

  .subcategory-link {
    font-size: 0.8125rem;
  }
}
</style>
