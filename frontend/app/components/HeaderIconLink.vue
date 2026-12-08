<script setup lang="ts">
defineProps<{
  icon: string
  label: string
  to: string
}>()
</script>

<template>
  <NuxtLink :to="to" class="header-icon-link">
    <v-icon :icon="icon" size="22" aria-hidden="true" />
    <span class="label">{{ label }}</span>
  </NuxtLink>
</template>

<style scoped>
.header-icon-link {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 4px 12px;
  border-radius: 8px;
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
  transition: background-color 0.2s, color 0.2s;
}

.header-icon-link:hover {
  background-color: rgba(var(--v-theme-primary), 0.08);
  color: rgb(var(--v-theme-primary-darken));
}

.label {
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
}

@media (max-width: 767px) {
  .header-icon-link {
    padding-inline: 4px;
  }
}
</style>
