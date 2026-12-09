<script setup lang="ts">
import { useTheme } from '~/composables/useTheme'
import type { ThemePref } from '~/utils/theme'

const { pref, setPref } = useTheme()
const options: { value: ThemePref; label: string; icon: string }[] = [
  { value: 'light', label: 'Светлая', icon: 'mdi-white-balance-sunny' },
  { value: 'dark', label: 'Тёмная', icon: 'mdi-weather-night' },
  { value: 'system', label: 'Авто', icon: 'mdi-theme-light-dark' },
]
</script>

<template>
  <div class="theme-switch" role="group" aria-label="Цветовая тема">
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      :aria-pressed="pref === option.value"
      :aria-label="option.value === 'system' ? 'Как в системе' : option.label"
      :title="option.value === 'system' ? 'Как в системе' : undefined"
      @click="setPref(option.value)"
    >
      <v-icon :icon="option.icon" :size="14" aria-hidden="true" />
      <span class="theme-label">{{ option.label }}</span>
    </button>
  </div>
</template>

<style scoped>
.theme-switch {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 2px;
  padding: 2px;
  border-radius: 20px;
  background: rgba(var(--v-theme-on-surface), 0.07);
}

.theme-switch button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 30px;
  padding: 3px 9px;
  border-radius: 18px;
  color: rgb(var(--v-theme-muted));
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}

.theme-switch button:hover,
.theme-switch button[aria-pressed='true'] {
  color: rgb(var(--v-theme-on-surface));
}

.theme-switch button[aria-pressed='true'] {
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.14);
}

.theme-switch button:focus-visible {
  outline: 2px solid rgb(var(--v-theme-primary));
  outline-offset: -2px;
}

@media (width < 600px) {
  .theme-switch {
    flex-wrap: nowrap;
  }

  .theme-switch button {
    min-width: 34px;
    justify-content: center;
  }

  .theme-label {
    display: none;
  }
}
</style>
