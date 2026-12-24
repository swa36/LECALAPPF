<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import { articleJsonLd, BLOG_PATH, BLOG_TITLE, type BlogArticle } from '~/utils/blog'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { slugSegment } from '~/utils/routeSlug'

const apiPath = `/api/v1/blog/articles/${slugSegment(useRoute().params.slug)}/`
const article = await useApiPage<BlogArticle>(apiPath, apiPath, { ogType: 'article' })

const { public: { siteUrl } } = useRuntimeConfig()
const crumbs = computed(() => article.value
  ? [{ name: BLOG_TITLE, path: BLOG_PATH }, { name: article.value.title, path: article.value.seo.canonical }]
  : [])
useHead(() => ({
  script: article.value
    ? jsonLdScripts([articleJsonLd(article.value, siteUrl), breadcrumbJsonLd(crumbs.value, siteUrl)])
    : [],
}))
</script>

<template>
  <div v-if="article" class="article-page">
    <div class="article-top">
      <Breadcrumbs :items="crumbs" />
      <BlogEditButtons :article-id="article.id" />
    </div>
    <BlogView :article="article" />
    <section v-if="article.related.length" class="article-related" aria-labelledby="article-related-title">
      <h2 id="article-related-title">Ещё по теме</h2>
      <BlogGrid :articles="article.related" />
    </section>
  </div>
</template>

<style scoped>
.article-top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 18px;
}

.article-related {
  margin-top: 32px;
}

.article-related h2 {
  margin-bottom: 14px;
  font-size: 1.375rem;
  font-weight: 800;
}
</style>
