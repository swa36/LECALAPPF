<script setup lang="ts">
import { homeBreadcrumb, type BreadcrumbItem } from '~/utils/jsonld'

const props = defineProps<{ items: BreadcrumbItem[] }>()
const crumbs = computed(() => [homeBreadcrumb, ...props.items])
</script>

<template>
  <nav class="breadcrumbs" aria-label="Хлебные крошки">
    <ol class="breadcrumbs-list">
      <li v-for="(item, index) in crumbs" :key="index" class="breadcrumbs-item">
        <span v-if="index === crumbs.length - 1" aria-current="page">{{ item.name }}</span>
        <NuxtLink v-else-if="item.path" :to="item.path">{{ item.name }}</NuxtLink>
        <span v-else>{{ item.name }}</span>
        <span v-if="index < crumbs.length - 1" aria-hidden="true">/</span>
      </li>
    </ol>
  </nav>
</template>

<style scoped>
.breadcrumbs {
  /* Длинные названия моделей не должны переноситься на новую строку после загрузки шрифта. */
  font-family: system-ui, sans-serif;
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
  line-height: 1.5;
}

.breadcrumbs-list {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.breadcrumbs-item {
  display: inline-flex;
  gap: 8px;
  min-width: 0;
  overflow-wrap: anywhere;
}

.breadcrumbs a {
  color: rgb(var(--v-theme-primary-darken));
  text-decoration: none;
}

.breadcrumbs a:hover,
.breadcrumbs a:focus-visible {
  text-decoration: underline;
}
</style>
