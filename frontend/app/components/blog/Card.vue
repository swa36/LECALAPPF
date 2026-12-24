<script setup lang="ts">
import { articleDate, articleLabel, BLOG_PATH, type BlogCard } from '~/utils/blog'

/** lead — большая карточка ленты, row — компактная строка в карточке товара. */
defineProps<{ article: BlogCard, variant?: 'lead' | 'row' }>()
</script>

<template>
  <NuxtLink :to="`${BLOG_PATH}${article.slug}/`" class="article-card" :class="variant && `article-card--${variant}`">
    <BlogPhoto
      v-if="article.cover"
      :image="article.cover"
      :preset="variant === 'lead' ? 'large' : 'card'"
      :eager="variant === 'lead'"
      class="article-photo"
    />
    <span class="article-text">
      <span class="article-label">{{ articleLabel(article) }}</span>
      <strong>{{ article.title }}</strong>
      <span v-if="variant === 'lead' && article.description" class="article-description">{{ article.description }}</span>
      <time v-if="variant !== 'row' && article.published_at" :datetime="article.published_at">
        {{ articleDate(article.published_at) }}
      </time>
    </span>
  </NuxtLink>
</template>

<style scoped>
.article-card {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-width: 0;
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  overflow-wrap: anywhere;
}

.article-card:hover,
.article-card:focus-visible {
  border-color: rgb(var(--v-theme-primary));
}

.article-photo {
  display: block;
  width: 100%;
  height: auto;
  aspect-ratio: 16 / 9;
  background: rgb(var(--v-theme-chip));
  object-fit: cover;
}

.article-text {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  padding: 14px 16px 16px;
}

.article-text strong {
  order: -1;
  font-size: 1rem;
  font-weight: 700;
  line-height: 1.35;
}

.article-label,
.article-text time,
.article-description {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
  line-height: 1.4;
}

.article-text time {
  margin-top: auto;
  font-size: 0.75rem;
}

.article-card--row {
  flex-direction: row;
}

.article-card--row .article-photo {
  flex: none;
  width: 124px;
  min-height: 104px;
  aspect-ratio: auto;
  /* Высоту строки задаёт текст, а не пропорции фото. */
  contain: size;
}

.article-card--row .article-text {
  gap: 6px;
  justify-content: center;
  padding: 10px 12px;
}

.article-card--row strong {
  display: -webkit-box;
  overflow: hidden;
  font-size: 0.875rem;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.article-card--row .article-label {
  font-size: 0.75rem;
}

@media (width >= 768px) {
  .article-card--lead {
    display: grid;
    grid-template-columns: minmax(0, 1.22fr) minmax(0, 1fr);
    border-radius: 16px;
  }

  .article-card--lead .article-text {
    gap: 12px;
    justify-content: center;
    padding: 28px 32px;
  }

  .article-card--lead .article-text strong {
    order: 0;
    font-size: clamp(1.375rem, 2.6vw, 1.75rem);
    font-weight: 800;
    line-height: 1.22;
    text-wrap: balance;
  }

  .article-card--lead .article-description {
    font-size: 0.9375rem;
    line-height: 1.6;
  }

  .article-card--lead time {
    margin-top: 0;
  }
}

@media (width < 768px) {
  .article-card--lead strong {
    font-size: 1.25rem;
    font-weight: 800;
    line-height: 1.22;
  }
}
</style>
