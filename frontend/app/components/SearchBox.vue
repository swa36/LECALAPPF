<script setup lang="ts">
import type { components } from '~/types/api'
import { formatPrice } from '~/utils/format'

type Suggestion = { name: string, path: string, subtitle: string }

const api = useStorefrontApi()
const submitButton = useTemplateRef<HTMLButtonElement>('submitButton')
const searchText = ref('')
const query = computed(() => searchText.value.trim())
const suggestions = shallowRef<Suggestion[]>([])
const searchLoading = ref(false)
const searchMenuOpen = ref(false)
let queryForButton = ''

watch(query, (q, _, onCleanup) => {
  suggestions.value = []
  searchLoading.value = q.length >= 2
  if (!searchLoading.value) {
    searchMenuOpen.value = false
    return
  }

  let outdated = false
  const timer = setTimeout(async () => {
    const data = await api.get<components['schemas']['SearchResults']>('/api/v1/search/', {
      q,
      page_size: 5,
    }).catch(() => null)

    // Быстрый ввод может оставить несколько запросов в работе.
    if (outdated || q !== query.value) return
    searchLoading.value = false
    if (!data) return

    suggestions.value = [
      ...data.vehicles.map(({ title, path, kind }) => ({
        name: title, path, subtitle: kind === 'make' ? 'Марка' : 'Модель',
      })),
      ...data.results.slice(0, 5).map(({ name, path, price }) => ({
        name, path, subtitle: formatPrice(price),
      })),
    ]
  }, 300)

  onCleanup(() => {
    outdated = true
    clearTimeout(timer)
  })
})

function clearSearch() {
  searchText.value = ''
  queryForButton = ''
  searchMenuOpen.value = false
}

function keepQueryForButton(event: FocusEvent) {
  // Vuetify сбрасывает текст при уходе из поля, в том числе по Tab на лупу.
  if (event.relatedTarget === submitButton.value) queryForButton = query.value
  if (event.target === submitButton.value) queryForButton = ''
}

function goToSearch() {
  const q = query.value || queryForButton
  if (!q) return
  clearSearch()
  return navigateTo({ path: '/search/', query: { q } })
}

function onEnter(event: KeyboardEvent) {
  if (event.isComposing || !(event.target instanceof HTMLInputElement)) return
  event.preventDefault()
  event.stopPropagation()
  return goToSearch()
}

async function selectSuggestion(path: string | null) {
  if (!path) return
  // После события выбора компонент ещё записывает название пункта в поле.
  await nextTick()
  clearSearch()
  return navigateTo(path)
}

const route = useRoute()
watch(() => route.fullPath, clearSearch)
</script>

<template>
  <form
    role="search"
    class="header-search"
    @submit.prevent="goToSearch"
    @keydown.enter.capture="onEnter"
    @focusout="keepQueryForButton"
  >
    <v-autocomplete
      :model-value="null"
      v-model:search="searchText"
      v-model:menu="searchMenuOpen"
      :items="suggestions"
      item-title="name"
      item-value="path"
      density="comfortable"
      variant="outlined"
      placeholder="Марка, модель, артикул или товар"
      aria-label="Поиск по магазину"
      enterkeyhint="search"
      autocomplete="off"
      no-filter
      hide-details
      hide-no-data
      :menu-icon="null"
      :loading="searchLoading"
      @update:model-value="selectSuggestion"
    >
      <template #item="{ item, props: itemProps }">
        <v-list-item v-bind="itemProps" :subtitle="item.raw.subtitle" />
      </template>
      <template #append-inner>
        <button ref="submitButton" type="submit" class="search-button" aria-label="Найти" @mousedown.prevent>
          <v-icon icon="mdi-magnify" size="22" aria-hidden="true" />
        </button>
      </template>
    </v-autocomplete>
  </form>
</template>

<style scoped>
.header-search :deep(.v-field) {
  --v-field-border-opacity: 1;
  border-radius: 10px;
  padding-right: 0;
}

.header-search :deep(.v-field__outline) {
  --v-field-border-width: 2px;
  color: rgb(var(--v-theme-primary));
}

.header-search :deep(.v-field__input) {
  min-width: 0;
  padding-inline: 14px 6px;
  font-size: 14px;
}

.header-search :deep(.v-field__append-inner) {
  padding-top: 0;
}

.search-button {
  position: relative;
  z-index: 1;
  display: grid;
  place-items: center;
  align-self: stretch;
  min-width: 48px;
  border-radius: 0 10px 10px 0;
  background: rgb(var(--v-theme-primary));
  color: rgb(var(--v-theme-on-primary));
}

.search-button:hover {
  background: rgb(var(--v-theme-primary-darken));
}

.search-button:focus-visible {
  outline: 2px solid rgb(var(--v-theme-on-primary));
  outline-offset: -4px;
}
</style>
