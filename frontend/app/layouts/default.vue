<script setup lang="ts">
import type { components } from '~/types/api'

const api = useStorefrontApi()
const { data: pages } = await useAsyncData('pages-menu', () =>
  api.get<components['schemas']['PageMenu'][]>('/api/v1/pages/'),
)
const {
  data: categories,
  status: categoriesStatus,
  execute: fetchCategories,
} = useAsyncData(
  'categories-tree',
  () => api.get<components['schemas']['CategoryTree'][]>('/api/v1/categories/'),
  { immediate: false, dedupe: 'defer' },
)

function loadCategories() {
  if (!categories.value && categoriesStatus.value !== 'pending') void fetchCategories()
}

const footerRef = useTemplateRef<HTMLElement>('footerRef')
let footerObserver: IntersectionObserver | undefined

onMounted(() => {
  if (!footerRef.value) return
  if (!('IntersectionObserver' in window)) {
    loadCategories()
    return
  }

  footerObserver = new IntersectionObserver(([entry]) => {
    if (!entry?.isIntersecting) return
    footerObserver?.disconnect()
    loadCategories()
  })
  footerObserver.observe(footerRef.value)
})

onUnmounted(() => footerObserver?.disconnect())

useHead({
  script: [{
    // Учитываем высоту фиксированной шапки сразу после разбора HTML.
    key: 'header-offset-init',
    tagPosition: 'bodyClose',
    innerHTML: '(function(){var h=document.querySelector(".storefront-header");' +
      'if(h)document.documentElement.style.setProperty("--app-header-height",h.offsetHeight+"px")})()',
  }],
})
</script>

<template>
  <v-app class="storefront">
    <AppHeader
      :pages="pages ?? []"
      :categories="categories ?? []"
      :categories-status="categoriesStatus"
      @load-categories="loadCategories"
    />
    <v-main class="storefront-main">
      <div class="storefront-container storefront-content">
        <slot />
      </div>
    </v-main>
    <div ref="footerRef">
      <AppFooter :pages="pages ?? []" :categories="categories ?? []" />
    </div>
  </v-app>
</template>

<style>
.storefront {
  font-family: 'Montserrat', sans-serif;
}

.storefront-container {
  max-width: 1200px;
  margin-inline: auto;
  padding-inline: 20px;
}

.storefront-content {
  padding-block: 24px;
}

.v-main.storefront-main {
  padding-top: var(--app-header-height, 114px);
  transition: none;
}

@media (max-width: 767px) {
  .storefront-container {
    padding-inline: 12px;
  }

  .v-main.storefront-main {
    padding-top: var(--app-header-height, 166px);
  }
}
</style>
