<script setup lang="ts">
defineProps<{ items: { id: string, text: string }[] }>()
</script>

<template>
  <nav class="contents" aria-label="Содержание">
    <strong>Содержание</strong>
    <a v-for="item in items" :key="item.id" :href="`#${item.id}`">{{ item.text }}</a>
  </nav>
</template>

<style scoped>
.contents {
  display: grid;
  gap: 2px;
  padding: 16px 18px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  font-size: 0.875rem;
  line-height: 1.4;
}

.contents strong {
  padding-bottom: 6px;
  font-size: 0.9375rem;
}

.contents a {
  padding-block: 9px;
  border-top: 1px dashed rgb(var(--v-border-color));
  color: inherit;
  text-decoration: none;
}

.contents a:hover,
.contents a:focus-visible {
  color: rgb(var(--v-theme-primary-darken));
}
</style>
