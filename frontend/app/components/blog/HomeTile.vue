<script setup lang="ts">
import type { components } from '~/types/api'
import { BLOG_PATH } from '~/utils/blog'

defineProps<{ article: components['schemas']['BlogLatest'] }>()
</script>

<template>
  <section class="home-article" aria-label="Последняя статья">
    <BlogPhoto v-if="article.cover" :image="article.cover" preset="large" class="home-article-photo" />
    <div class="home-article-text">
      <NuxtLink :to="BLOG_PATH" class="home-article-badge">Статьи</NuxtLink>
      <NuxtLink :to="`${BLOG_PATH}${article.slug}/`" class="home-article-title">
        <strong>{{ article.title }}</strong>
        <span v-if="article.description">{{ article.description }}</span>
      </NuxtLink>
      <NuxtLink :to="BLOG_PATH" class="home-article-all">
        Все статьи <v-icon icon="mdi-arrow-right" size="18" aria-hidden="true" />
      </NuxtLink>
    </div>
  </section>
</template>

<style scoped>
.home-article {
  position: relative;
  display: flex;
  min-height: 250px;
  overflow: hidden;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.home-article:hover {
  border-color: rgb(var(--v-theme-primary));
}

.home-article-photo {
  position: absolute;
  top: 0;
  right: 0;
  width: 62%;
  height: 100%;
  mask-image: linear-gradient(90deg, transparent, #000 38%);
  object-fit: cover;
}

.home-article-text {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  width: 42%;
  padding: 24px 28px;
}

.home-article-badge,
.home-article-all {
  position: relative;
  z-index: 1;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-height: 36px;
  color: rgb(var(--v-theme-primary-darken));
  font-size: 0.875rem;
  font-weight: 700;
  text-decoration: none;
}

.home-article-badge {
  padding: 0 14px;
  border-radius: 18px;
  background: #365edc;
  color: #fff;
  font-size: 0.8125rem;
}

.home-article-title {
  display: grid;
  gap: 8px;
  color: inherit;
  text-decoration: none;
  overflow-wrap: anywhere;
}

/* Вся плитка ведёт в статью, кнопки «Статьи» и «Все статьи» лежат выше. */
.home-article-title::after {
  position: absolute;
  inset: 0;
  content: '';
}

.home-article-title strong {
  font-size: clamp(1.25rem, 2.4vw, 1.625rem);
  font-weight: 800;
  line-height: 1.22;
  text-wrap: balance;
}

.home-article-title span {
  display: -webkit-box;
  overflow: hidden;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
  line-height: 1.55;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.home-article-all:hover,
.home-article-all:focus-visible {
  text-decoration: underline;
}

@media (width < 768px) {
  .home-article {
    min-height: 330px;
  }

  .home-article-photo {
    width: 100%;
    height: 190px;
    mask-image: linear-gradient(180deg, #000 62%, transparent);
  }

  .home-article-text {
    justify-content: flex-start;
    width: 100%;
    padding: 176px 16px 16px;
  }

  .home-article-badge {
    position: absolute;
    top: 16px;
    left: 16px;
  }
}
</style>
