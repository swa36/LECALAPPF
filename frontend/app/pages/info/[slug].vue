<script setup lang="ts">
import type { components } from '~/types/api'

const route = useRoute()
const page = await useApiPage<components['schemas']['PageDetail']>(
  'info-page',
  () => '/api/v1/pages/' + encodeURIComponent(String(route.params.slug)) + '/',
)
</script>

<template>
  <div v-if="page" class="info-page">
    <Breadcrumbs :items="[{ name: page.title, path: page.seo.canonical }]" />
    <h1>{{ page.title }}</h1>
    <article class="storefront-prose info-content" v-html="page.content" />
  </div>
</template>

<style scoped>
.info-page h1 {
  margin: 12px 0 20px;
  font-size: clamp(1.5rem, 4vw, 1.75rem);
  font-weight: 700;
  line-height: 1.25;
  overflow-wrap: anywhere;
}

.info-content {
  overflow-x: auto;
  padding: clamp(16px, 3vw, 28px);
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}
</style>
