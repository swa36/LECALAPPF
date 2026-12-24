<script setup lang="ts">
import { coverageLinks } from '~/editor/blocks'
import type { ArticleLinks, BlogItem, BlogOption, Coverage, StoredBlock } from '~/editor/types'
import { formatCount } from '~/utils/format'

const props = defineProps<{
  options: BlogOption[]
  items: BlogItem[]
  blocks: StoredBlock[]
  error?: string
}>()
const links = defineModel<ArticleLinks>({ required: true })
const { request } = useBlogEditorApi()
const variants = useImageVariants()
const productForms = { one: 'товар', few: 'товара', many: 'товаров' }

// Подписи уже выбранного приходят со статьёй, новые добавляются при выборе.
const options = shallowRef([...props.options])
const items = shallowRef([...props.items])
const chosen = (kinds: BlogOption['kind'][]) => kinds.flatMap(kind => links.value[kind].map(id =>
  options.value.find(option => option.kind === kind && option.id === id) ?? { kind, id, label: 'Удалено из каталога' }))
const cars = computed(() => chosen(['makes', 'car_models', 'generations']))
const categories = computed(() => chosen(['categories']))
const products = computed(() => links.value.products.map(id => items.value.find(item => item.id === id)
  ?? { id, name: 'Удалено из каталога', article: '', path: '', image: null }))

function add(option: BlogOption) {
  options.value = [...options.value, option]
  links.value = { ...links.value, [option.kind]: [...links.value[option.kind], option.id] }
}
function remove({ kind, id }: BlogOption) {
  links.value = { ...links.value, [kind]: links.value[kind].filter(value => value !== id) }
}
function addProduct(item: BlogItem) {
  items.value = [...items.value, item]
  links.value = { ...links.value, products: [...links.value.products, item.id] }
}
function removeProduct({ id }: BlogItem) {
  links.value = { ...links.value, products: links.value.products.filter(value => value !== id) }
}

const payload = computed(() => coverageLinks(links.value, props.blocks))
const coverage = ref<Coverage | null>(null)
const failed = ref(false)
watch(() => JSON.stringify(payload.value), (_json, _previous, onCleanup) => {
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const result = await request<Coverage>('coverage/', {
        method: 'POST', body: payload.value, signal: controller.signal,
      })
      if (controller.signal.aborted) return
      coverage.value = result
      failed.value = false
    } catch {
      if (!controller.signal.aborted) failed.value = true
    }
  }, 400)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
}, { immediate: true })

const explanation = computed(() => {
  if (!coverage.value) return ''
  const { by_match: matched, direct } = coverage.value
  const reason = links.value.for_all ? 'все карточки сайта'
    : cars.value.length && categories.value.length ? 'совпали и авто, и вид лекал'
      : cars.value.length ? 'совпало авто' : 'совпал вид лекал'
  const parts = [
    links.value.for_all || cars.value.length || categories.value.length ? `${reason} — ${matched}` : '',
    direct ? `выбраны или вставлены в текст — ${direct}` : '',
  ].filter(Boolean)
  if (!parts.length) return 'Привязок нет: статья будет только в ленте.'
  const text = parts.join(', ')
  return `${text.charAt(0).toUpperCase()}${text.slice(1)}. В карточке видны три самые подходящие статьи.`
})
</script>

<template>
  <aside class="links" aria-labelledby="blog-links-title">
    <h2 id="blog-links-title">Где показывать</h2>
    <BlogEditorPicker
      v-slot="{ row }" title="Авто" placeholder="Марка, модель или поколение" path="cars/" :selected="cars"
      @add="add" @remove="remove"
    >
      {{ row.label }}
    </BlogEditorPicker>
    <BlogEditorPicker
      v-slot="{ row }" title="Вид лекал" placeholder="Салон, фары, зеркала…" path="categories/" eager
      :selected="categories" @add="add" @remove="remove"
    >
      {{ row.label }}
    </BlogEditorPicker>
    <BlogEditorPicker
      v-slot="{ row }" title="Товары" placeholder="Название или артикул" path="products/" :selected="products"
      @add="addProduct" @remove="removeProduct"
    >
      <span class="links-product">
        <img v-if="row.image" :src="variants.src(row.image, 'thumb')" alt="" width="36" height="46" loading="lazy">
        <span>{{ row.name }}<small>{{ row.article }}</small></span>
      </span>
    </BlogEditorPicker>
    <label class="links-all">
      <input
        type="checkbox" :checked="links.for_all"
        @change="links = { ...links, for_all: ($event.target as HTMLInputElement).checked }"
      >
      Показывать во всех карточках
    </label>
    <p v-if="error" class="text-error" role="alert">{{ error }}</p>

    <div class="links-result" aria-live="polite">
      <template v-if="failed">Не удалось посчитать карточки.</template>
      <template v-else-if="coverage">
        <strong>Покажется в карточках: {{ coverage.count.toLocaleString('ru-RU') }}</strong>
        <span>{{ explanation }}</span>
        <span v-if="coverage.brand_only" class="links-warning">
          <v-icon icon="mdi-alert-outline" size="18" aria-hidden="true" />
          {{ formatCount(coverage.brand_only, productForms) }} «на всю марку» сюда не войдут: модель у них не указана.
          Чтобы захватить и их, выберите марку целиком.
        </span>
      </template>
      <template v-else>Считаем карточки…</template>
    </div>
  </aside>
</template>

<style scoped>
.links {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 18px;
  align-content: start;
  padding: 20px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.links h2 {
  font-size: 1.125rem;
  font-weight: 800;
}

.links-product {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 0.8125rem;
  font-weight: 500;
}

.links-product img {
  flex: none;
  border-radius: 6px;
  object-fit: cover;
}

.links-product small {
  display: block;
  color: rgb(var(--v-theme-muted));
  font-size: inherit;
}

.links-all {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 44px;
  font-size: 0.875rem;
  cursor: pointer;
}

.links-all input {
  width: 20px;
  height: 20px;
  accent-color: rgb(var(--v-theme-primary));
}

.links-result {
  display: grid;
  gap: 6px;
  padding: 14px 16px;
  border-radius: 12px;
  background: rgb(var(--v-theme-chip));
  font-size: 0.875rem;
  line-height: 1.5;
}

.links-result strong {
  font-size: 1rem;
}

.links-warning {
  padding-top: 6px;
  border-top: 1px dashed rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}

.links-warning .v-icon {
  color: rgb(var(--v-theme-primary-darken));
}

@media (width < 960px) {
  .links {
    padding: 16px 12px;
    border: 0;
    border-radius: 0;
  }
}
</style>
