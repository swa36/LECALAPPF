<script setup lang="ts">
import type { components } from '~/types/api'

const open = defineModel<boolean>({ required: true })

defineProps<{
  categories: components['schemas']['CategoryTree'][]
  status: 'idle' | 'pending' | 'success' | 'error'
  pages: components['schemas']['PageMenu'][]
}>()

const emit = defineEmits<{ retry: [] }>()
</script>

<template>
  <v-navigation-drawer
    id="storefront-catalog"
    v-model="open"
    class="catalog-drawer"
    temporary
    touchless
    capture-focus
    retain-focus
    :width="360"
    role="dialog"
    :aria-modal="open ? true : undefined"
    aria-labelledby="storefront-catalog-title"
    @keydown.esc.stop="open = false"
  >
    <template #prepend>
      <div class="catalog-heading">
        <h2 id="storefront-catalog-title">Каталог</h2>
        <v-btn
          icon="mdi-close"
          variant="text"
          aria-label="Закрыть каталог"
          @click="open = false"
        />
      </div>
    </template>

    <nav class="catalog-links" aria-label="Разделы каталога">
      <NuxtLink to="/cars/" class="catalog-link car-pick" @click="open = false">
        <v-icon icon="mdi-car-side" size="20" aria-hidden="true" />
        Подбор по авто
      </NuxtLink>

      <p v-if="status === 'pending'" class="catalog-status" role="status">Загружаем категории…</p>
      <div v-else-if="status === 'error'" class="catalog-status" role="status">
        <p>Не удалось загрузить категории.</p>
        <v-btn variant="text" color="primary" @click="emit('retry')">Повторить</v-btn>
      </div>

      <ul class="category-list">
        <li v-for="category in categories" :key="category.path">
          <details v-if="category.children.length" class="category-group">
            <summary class="catalog-link">
              <span>{{ category.name }}</span>
              <span class="category-count">{{ category.count }}</span>
              <v-icon icon="mdi-chevron-down" size="18" class="category-chevron" aria-hidden="true" />
            </summary>
            <NuxtLink :to="category.path" class="catalog-link category-child" @click="open = false">
              Все товары раздела
            </NuxtLink>
            <NuxtLink
              v-for="child in category.children"
              :key="child.path"
              :to="child.path"
              class="catalog-link category-child"
              @click="open = false"
            >
              <span>{{ child.name }}</span>
              <span class="category-count">{{ child.count }}</span>
            </NuxtLink>
          </details>
          <NuxtLink v-else :to="category.path" class="catalog-link" @click="open = false">
            <span>{{ category.name }}</span>
            <span class="category-count">{{ category.count }}</span>
          </NuxtLink>
        </li>
      </ul>
    </nav>

    <nav v-if="pages.length" class="catalog-links mobile-pages" aria-label="Информация о магазине">
      <NuxtLink v-for="page in pages" :key="page.path" :to="page.path" class="catalog-link" @click="open = false">
        {{ page.title }}
      </NuxtLink>
    </nav>
  </v-navigation-drawer>
</template>

<style scoped>
.catalog-drawer {
  max-width: 100vw;
}

.catalog-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px 8px 20px;
  border-bottom: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
}

.catalog-heading h2 {
  font-size: 20px;
  font-weight: 700;
}

.catalog-links {
  padding: 8px 12px;
}

.category-list {
  list-style: none;
  padding: 0;
}

.catalog-link {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  padding: 8px;
  border-radius: 8px;
  color: inherit;
  text-decoration: none;
  font-size: 14px;
  overflow-wrap: anywhere;
}

.catalog-link:hover {
  background: rgba(var(--v-theme-primary), 0.08);
}

.car-pick {
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
}

.category-group summary {
  cursor: pointer;
  list-style: none;
}

.category-group summary::-webkit-details-marker {
  display: none;
}

.category-group[open] .category-chevron {
  transform: rotate(180deg);
}

.category-count {
  margin-left: auto;
  color: rgb(var(--v-theme-muted));
  font-size: 12px;
}

.category-child {
  padding-left: 24px;
}

.catalog-status {
  margin: 8px;
  color: rgb(var(--v-theme-muted));
  font-size: 14px;
}

.mobile-pages {
  display: none;
}

@media (max-width: 767px) {
  .mobile-pages {
    display: block;
    border-top: 1px solid rgba(var(--v-border-color), var(--v-border-opacity));
  }
}
</style>
