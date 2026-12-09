<script setup lang="ts">
import type { components } from '~/types/api'

defineProps<{
  zones: components['schemas']['ZoneFacet'][]
  modelValue?: string
}>()

defineEmits<{ 'update:modelValue': [zone: string | undefined] }>()
</script>

<template>
  <fieldset class="zone-filter">
    <legend>Зона оклейки</legend>
    <div class="zone-chips">
      <button
        type="button"
        :aria-pressed="!modelValue"
        @click="$emit('update:modelValue', undefined)"
      >
        Все зоны
      </button>
      <button
        v-for="zone in zones"
        :key="zone.slug"
        type="button"
        :aria-pressed="modelValue === zone.slug"
        @click="$emit('update:modelValue', modelValue === zone.slug ? undefined : zone.slug)"
      >
        {{ zone.name }} · {{ zone.count }}
      </button>
    </div>
  </fieldset>
</template>

<style scoped>
.zone-filter {
  min-width: 0;
  border: 0;
}

.zone-filter legend {
  margin-bottom: 10px;
  font-size: 0.875rem;
  font-weight: 700;
}

.zone-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.zone-chips button {
  max-width: 100%;
  padding: 6px 11px;
  border: 1px solid transparent;
  border-radius: 16px;
  background: rgb(var(--v-theme-chip));
  color: rgb(var(--v-theme-on-surface));
  font-size: 0.8125rem;
  text-align: left;
  overflow-wrap: anywhere;
}

.zone-chips button[aria-pressed="true"],
.zone-chips button:hover,
.zone-chips button:focus-visible {
  border-color: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-primary-darken));
}

.zone-chips button[aria-pressed="true"] {
  background: rgba(var(--v-theme-primary), 0.12);
  font-weight: 600;
}

@media (width < 960px) {
  .zone-chips {
    flex-wrap: nowrap;
    overflow-x: auto;
    padding-block: 2px;
    scrollbar-width: none;
  }

  .zone-chips::-webkit-scrollbar {
    display: none;
  }

  .zone-chips button {
    flex: none;
    max-width: none;
    white-space: nowrap;
  }
}
</style>
