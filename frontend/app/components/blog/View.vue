<script setup lang="ts">
import { articleDate, tableOfContents, type BlogArticle } from '~/utils/blog'

/** Статья целиком: страница сайта и просмотр из редактора. */
const props = defineProps<{ article: BlogArticle }>()
const contents = computed(() => tableOfContents(props.article.blocks))
const cards = computed(() => props.article.products.map(product => product.card))
</script>

<template>
  <div class="article-columns" :class="{ 'article-columns--single': !contents.length }">
    <article>
      <header>
        <h1>{{ article.title }}</h1>
        <div v-if="article.published_at || article.links.length" class="article-meta">
          <time v-if="article.published_at" :datetime="article.published_at">{{ articleDate(article.published_at) }}</time>
          <template v-for="link in article.links" :key="link.name">
            <NuxtLink v-if="link.path" :to="link.path" class="article-tag">{{ link.name }}</NuxtLink>
            <span v-else class="article-tag">{{ link.name }}</span>
          </template>
        </div>
        <BlogPhoto v-if="article.cover" :image="article.cover" :alt="article.title" preset="large" eager class="article-cover" />
      </header>
      <BlogBody :blocks="article.blocks" :products="article.products">
        <template #after-lead>
          <BlogContents v-if="contents.length" :items="contents" class="contents-inline" />
        </template>
      </BlogBody>
    </article>
    <aside v-if="contents.length">
      <BlogContents :items="contents" />
    </aside>
  </div>

  <section v-if="cards.length" class="article-products" aria-labelledby="article-products-title">
    <h2 id="article-products-title">Товары из статьи</h2>
    <ProductResults :listing="{ results: cards, page: 1, pages: 1 }" />
  </section>
</template>

<style scoped>
.article-columns {
  display: grid;
  grid-template-columns: minmax(0, 780px) minmax(240px, 330px);
  gap: 44px;
}

.article-columns--single {
  grid-template-columns: minmax(0, 780px);
}

article,
header {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 22px;
}

h1 {
  font-size: clamp(1.5625rem, 3.6vw, 2.125rem);
  font-weight: 800;
  line-height: 1.2;
  overflow-wrap: anywhere;
  text-wrap: balance;
}

.article-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.article-meta time {
  margin-right: 6px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.article-tag {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 0 12px;
  border-radius: 16px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.8125rem;
  font-weight: 500;
  text-decoration: none;
}

a.article-tag:hover,
a.article-tag:focus-visible {
  color: rgb(var(--v-theme-primary-darken));
}

.article-cover {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 16px;
  aspect-ratio: 16 / 9;
  background: rgb(var(--v-theme-chip));
  object-fit: cover;
}

aside > * {
  position: sticky;
  top: calc(var(--app-header-height, 114px) + 16px);
}

.article-columns .contents-inline {
  display: none;
}

.article-products {
  margin-top: 32px;
}

.article-products h2 {
  margin-bottom: 14px;
  font-size: 1.375rem;
  font-weight: 800;
}

@media (width < 960px) {
  .article-columns {
    grid-template-columns: minmax(0, 780px);
  }

  aside {
    display: none;
  }

  .article-columns .contents-inline {
    display: grid;
  }
}

@media (width < 768px) {
  article,
  header {
    gap: 18px;
  }
}
</style>
