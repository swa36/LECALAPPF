<script setup lang="ts">
import { BLOG_PATH, carFromPath, type BlogCard } from '~/utils/blog'

const props = defineProps<{ slug: string, generationPath?: string }>()
const api = useStorefrontApi()
const { data: state } = useNuxtData<{ has_articles: boolean }>('blog-state')

// Статьи — дополнение к карточке товара: сбой или долгий ответ просто оставляет её без блока.
const { data: articles } = await useAsyncData(
  () => `product-articles:${props.generationPath ?? ''}${props.slug}`,
  async () => {
    if (state.value?.has_articles === false) return []
    return api.request<BlogCard[]>(`/api/v1/blog/for-product/${props.slug}/`, {
      query: { car: carFromPath(props.generationPath) }, timeout: 2_000, noRetry: true,
    }).catch(() => [])
  },
)
</script>

<template>
  <section v-if="articles?.length" class="product-articles" aria-labelledby="product-articles-title">
    <div class="product-articles-heading">
      <h2 id="product-articles-title">Статьи</h2>
      <NuxtLink :to="BLOG_PATH">Все статьи</NuxtLink>
    </div>
    <BlogGrid :articles="articles" variant="row" />
  </section>
</template>

<style scoped>
.product-articles {
  margin-top: clamp(28px, 4vw, 44px);
  padding-top: clamp(20px, 3vw, 28px);
  border-top: 1px solid rgb(var(--v-border-color));
}

.product-articles-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 14px;
}

.product-articles h2 {
  font-size: 1.25rem;
  font-weight: 800;
}

.product-articles-heading a {
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 700;
  text-decoration: none;
}

.product-articles-heading a:hover {
  text-decoration: underline;
}

.product-articles :deep(.article-grid) {
  gap: 12px;
}
</style>
