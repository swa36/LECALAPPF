<script setup lang="ts">
defineProps<{
  items: { title: string; subtitle?: string; path: string; image: string | null }[]
  fallbackIcon?: string
}>()

const unavailableImages = ref(new Set<string>())
const variants = useImageVariants()
</script>

<template>
  <ul class="tile-grid">
    <li v-for="item in items" :key="item.path">
      <NuxtLink :to="item.path" class="tile">
        <div class="tile-photo">
          <img
            v-if="item.image && !unavailableImages.has(item.image)"
            :src="variants.src(item.image, 'card')"
            alt=""
            loading="lazy"
            @error="item.image && (variants.retry(item.image, 'card') || unavailableImages.add(item.image))"
          >
          <v-icon v-else :icon="fallbackIcon ?? 'mdi-car-side'" size="64" aria-hidden="true" />
        </div>
        <div class="tile-caption">
          <strong>{{ item.title }}</strong>
          <span v-if="item.subtitle">{{ item.subtitle }}</span>
        </div>
      </NuxtLink>
    </li>
  </ul>
</template>

<style scoped>
.tile-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
  padding: 0;
  list-style: none;
}

.tile {
  display: block;
  height: 100%;
  overflow: hidden;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-on-surface));
  text-decoration: none;
}

.tile:hover,
.tile:focus-visible {
  border-color: rgb(var(--v-theme-primary));
}

.tile-photo {
  display: grid;
  height: clamp(100px, 15vw, 128px);
  place-items: center;
  background: linear-gradient(rgb(var(--v-theme-chip)), rgb(var(--v-theme-surface)));
  color: rgb(var(--v-theme-muted));
}

.tile-photo img {
  width: 100%;
  height: 100%;
  min-height: 0;
  object-fit: contain;
}

.tile-caption {
  display: grid;
  gap: 4px;
  padding: 10px 12px 12px;
  font-size: 0.9375rem;
  overflow-wrap: anywhere;
}

.tile-caption span {
  color: rgb(var(--v-theme-muted));
  font-size: 0.75rem;
}

@media (max-width: 760px) {
  .tile-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
  }
}
</style>
