<script setup lang="ts">
import type { components } from '~/types/api'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'

const props = defineProps<{ page: components['schemas']['PageDetail'] }>()
const { public: { siteUrl } } = useRuntimeConfig()
useHead(() => ({
  script: jsonLdScripts([breadcrumbJsonLd([{ name: props.page.title, path: props.page.seo.canonical }], siteUrl)]),
}))
</script>

<template>
  <div class="info-page">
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
