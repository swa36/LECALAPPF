<script setup lang="ts">
import type { BlogCard } from '~/utils/blog'

defineProps<{ articles: BlogCard[], variant?: 'row' }>()
</script>

<template>
  <ul class="article-grid">
    <li v-for="article in articles" :key="article.id">
      <BlogCard :article="article" :variant="variant" />
    </li>
  </ul>
</template>

<style scoped>
.article-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(min(320px, 100%), 1fr));
  gap: 16px;
  padding: 0;
  margin: 0;
  list-style: none;
}
</style>
