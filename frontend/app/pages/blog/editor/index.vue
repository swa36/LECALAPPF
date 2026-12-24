<script setup lang="ts">
import type { components } from '~/types/api'
import { articleDate, BLOG_PATH, BLOG_TITLE, blogEditorPath } from '~/utils/blog'

type Row = components['schemas']['BlogEditorRow']

definePageMeta({ middleware: 'account' })
useHead({ title: 'Мои статьи' })
const { request } = useBlogEditorApi()
const confirmation = useTemplateRef<{ ask: (text: string, action: string) => Promise<boolean> }>('confirmation')
const error = ref('')

function status(row: Row) {
  if (!row.published) return row.slug ? 'Снята с публикации' : 'Черновик'
  return row.has_draft ? 'Опубликована, есть правки' : 'Опубликована'
}

async function remove(row: Row, reload: () => Promise<void>) {
  if (!await confirmation.value?.ask(`Удалить черновик «${row.title || 'Без заголовка'}»? Вернуть его не получится.`, 'Удалить')) return
  error.value = ''
  try {
    await request(`articles/${row.id}/`, { method: 'DELETE', body: { revision: row.revision } })
  } catch {
    error.value = 'Черновик не удалён: его изменили или пропала связь. Список обновлён, попробуйте ещё раз.'
  }
  await reload()
}
</script>

<template>
  <div class="my-articles">
    <Breadcrumbs :items="[{ name: BLOG_TITLE, path: BLOG_PATH }, { name: 'Мои статьи', path: null }]" />
    <div class="my-heading">
      <h1>Мои статьи</h1>
      <BlogEditButtons creating />
    </div>
    <p v-if="error" class="text-error" role="alert">{{ error }}</p>
    <ClientOnly>
      <BlogEditorLoad v-slot="{ data, reload }" path="articles/">
        <ul v-if="(data as Row[]).length" class="my-list">
          <li v-for="row in (data as Row[])" :key="row.id">
            <NuxtLink :to="blogEditorPath(row.id)">
              <strong>{{ row.title || 'Без заголовка' }}</strong>
              <span>{{ status(row) }} · изменена {{ articleDate(row.updated_at) }}</span>
            </NuxtLink>
            <v-btn
              v-if="!row.slug" icon="mdi-delete-outline" variant="text"
              :aria-label="`Удалить черновик «${row.title || 'Без заголовка'}»`" @click="remove(row, reload)"
            />
          </li>
        </ul>
        <p v-else class="my-empty">Статей пока нет. Нажмите «Новая статья», чтобы начать первую.</p>
      </BlogEditorLoad>
      <BlogEditorConfirm ref="confirmation" />
    </ClientOnly>
  </div>
</template>

<style scoped>
.my-articles {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
}

.my-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.my-heading h1 {
  font-size: clamp(1.5rem, 3vw, 1.75rem);
  font-weight: 800;
}

.my-list {
  display: grid;
  gap: 10px;
  padding: 0;
  list-style: none;
}

.my-list li,
.my-empty {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px 6px 18px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 14px;
  background: rgb(var(--v-theme-surface));
}

.my-empty {
  padding: 20px;
}

.my-list li:hover {
  border-color: rgb(var(--v-theme-primary));
}

.my-list a {
  display: grid;
  flex: 1;
  gap: 4px;
  min-width: 0;
  padding-block: 10px;
  color: inherit;
  text-decoration: none;
  overflow-wrap: anywhere;
}

.my-list span {
  color: rgb(var(--v-theme-muted));
  font-size: 0.8125rem;
}
</style>
