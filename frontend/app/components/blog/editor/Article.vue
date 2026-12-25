<script setup lang="ts">
import type EditorJS from '@editorjs/editorjs'
import type { BlogArticle } from '~/utils/blog'
import { BLOG_PATH } from '~/utils/blog'
import { fromEditor, toEditor } from '~/editor/blocks'
import { createDraftPatch } from '~/editor/draftPatch'
import { errorKind, errorText, fieldErrors } from '~/editor/errors'
import { createLostAnswer, type ArticleAction } from '~/editor/lostAnswer'
import { SAVE_STATUS_TEXT } from '~/editor/messages'
import { createSaveQueue, type SaveStatus } from '~/editor/saveQueue'
import {
  LINK_KEYS, PHOTO_TYPES, type ArticleLinks, type BlogImage, type BlogItem, type BlogVideo, type EditorArticle,
  type EditorState, type StoredBlock,
} from '~/editor/types'

const { initial } = defineProps<{ initial: EditorArticle }>()
const { request } = useBlogEditorApi()
const variants = useImageVariants()
const path = `articles/${initial.id}/`

const article = reactive({ ...initial })
const blocks = computed(() => article.blocks as StoredBlock[])
const links = ref(pickLinks())
const linksKey = ref(0)
const status = ref<SaveStatus>('saved')
const errors = ref<Record<string, string>>({})
const message = ref('')
const ready = ref(false)
const busy = ref(false)
const tab = ref<'text' | 'links'>('text')
const confirmation = useTemplateRef<{ ask: (text: string, action: string) => Promise<boolean> }>('confirmation')
const holder = useTemplateRef<HTMLElement>('holder')

function pickLinks() {
  return Object.fromEntries(LINK_KEYS.map(key => [key, article[key]])) as ArticleLinks
}

const cover = computed(() => article.photos.find(photo => photo.id === article.cover))
const stateText = computed(() => {
  const name = !article.published ? 'Черновик' : article.has_draft ? 'Опубликована, есть правки' : 'Опубликована'
  const time = new Date(article.updated_at).toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })
  return { name, saved: SAVE_STATUS_TEXT[status.value] + (status.value === 'saved' ? ` в ${time}` : '') }
})
/** Закреплено вверху: автор печатает внизу и иначе не узнает, что текст не сохраняется. */
const trouble = computed(() => ({
  conflict: 'Статью изменили в другой вкладке. Скопируйте свои правки и обновите страницу.',
  denied: 'Вход истёк, правки не сохраняются. Войдите снова в новой вкладке, текст останется на месте.',
  retrying: 'Нет связи. Правки сохранятся, когда она появится. Не закрывайте страницу.',
  forbidden: 'У вас больше нет доступа к редактору. Скопируйте текст, чтобы не потерять его.',
  missing: 'Статью удалили. Скопируйте текст, чтобы не потерять его.',
  invalid: Object.values(errors.value)[0] ?? 'Правки не сохранены.',
} as Partial<Record<SaveStatus, string>>)[status.value])
const locked = computed(() => ['conflict', 'missing', 'forbidden'].includes(status.value))

let editor: EditorJS | undefined
let observer: MutationObserver | undefined
let disposed = false
let resetting = false
let snapshot = 0

async function readBlocks() {
  const version = ++snapshot
  const saved = await editor!.save()
  const result = fromEditor(saved.blocks as StoredBlock[])
  if (version === snapshot) article.blocks = result
  return result
}

const queue = createSaveQueue({
  classify(error) {
    errors.value = fieldErrors(error)
    return errorKind(error)
  },
  onStatus: (value) => { status.value = value },
  async save() {
    await settleLost()
    await saveDraft(async () => {
      const current = await readBlocks()
      const { title, description, revision, cover: coverId } = article
      return { title, description, revision, cover: coverId, blocks: current, ...links.value }
    }, state => Object.assign(article, state))
    errors.value = {}
  },
})
const saveDraft = createDraftPatch((body: object) => request<EditorState>(path, { method: 'PATCH', body }))
const readArticle = () => request<EditorArticle>(path)
const lost = createLostAnswer(readArticle)

/** Только номер и статус: текст на экране новее того, что ответил сервер. */
function applyState({ revision, published, slug, has_draft, updated_at, published_at, modified_at }: EditorState) {
  Object.assign(article, { revision, published, slug, has_draft, updated_at, published_at, modified_at })
}
async function settleLost() {
  const state = await lost.settle()
  if (!state) return
  applyState(state)
  await refreshNuxtData('blog-state')
}
async function act<Answer extends EditorState>(action: ArticleAction) {
  await settleLost()
  const { revision, published, has_draft, modified_at } = article
  return lost.run(action, { revision, published, has_draft, modified_at }, () => request<Answer>(`${path}${action}/`, {
    method: 'POST', body: { revision },
  }))
}

function changed() {
  if (ready.value && !resetting) queue.change()
}
/** Ввод автора: прошлое сообщение прочитано. Отложенные события Editor.js его стирать не должны. */
function typed() {
  message.value = ''
  changed()
}
/** Editor.js сообщает и о перерисовке без правок (открылась статья, загрузилось видео): сверяем сами блоки. */
async function blocksChanged() {
  if (!ready.value || resetting) return
  const before = JSON.stringify(article.blocks)
  try {
    if (JSON.stringify(await readBlocks()) === before) return
  } catch { /* не прочиталось — безопаснее сохранить */ }
  changed()
}
watch(links, typed)

// Вход в соседней вкладке: сохраняем, как только автор вернулся. Сохранять нечего — проверяем вход чтением статьи.
function retryAfterLogin() {
  if (status.value === 'denied') queue.exclusive(readArticle).catch(() => {})
}

const uploads = ref(0)
const waiting = new Map<number, File>()
let nextKey = 0
let lastUpload: Promise<unknown> = Promise.resolve()

/** По одному: пачка фото не должна занять всю мобильную сеть и рабочие процессы сервера. */
function upload(file: File): Promise<BlogImage> {
  uploads.value++
  const result = lastUpload.then(async () => {
    const body = new FormData()
    body.append('image', file)
    const photo = await request<BlogImage>(`${path}images/`, { method: 'POST', body })
    article.photos.push(photo)
    return photo
  })
  lastUpload = result.catch(() => {})
  return result.finally(() => { uploads.value-- })
}

const coverInput = useTemplateRef<HTMLInputElement>('coverInput')
const coverFile = shallowRef<File>()
const coverError = ref('')
async function setCover(file?: File) {
  if (!file) return
  coverFile.value = file
  coverError.value = ''
  if (coverInput.value) coverInput.value.value = ''
  try {
    article.cover = (await upload(file)).id
    coverFile.value = undefined
    delete errors.value.cover
    changed()
  } catch (error) {
    coverError.value = errorText(error, 'Не удалось загрузить обложку. Проверьте связь.')
  }
}

const tools = [
  { type: 'photo', label: 'Фото', icon: 'mdi-image-outline' },
  { type: 'video', label: 'Видео', icon: 'mdi-play-box-outline' },
  { type: 'product', label: 'Товар', icon: 'mdi-cube-outline' },
  { type: 'header', label: 'Заголовок', icon: 'mdi-format-title' },
  { type: 'list', label: 'Список', icon: 'mdi-format-list-bulleted' },
  { type: 'warning', label: 'Важно', icon: 'mdi-alert-outline' },
]
function insert(type: string) {
  if (!editor) return
  const { blocks: list, caret } = editor
  const current = list.getCurrentBlockIndex()
  let index = current < 0 ? list.getBlocksCount() : current + 1
  // Пустой абзац под курсором заменяем, а не оставляем дыру над новым блоком.
  const active = current < 0 ? undefined : list.getBlockByIndex(current)
  const replace = active?.name === 'paragraph' && active.isEmpty
  if (replace) index = current
  list.insert(type, {}, {}, index, true, replace)
  const added = list.getBlockByIndex(index)?.holder
  if (type === 'header' || type === 'list') caret.setToBlock(index)
  // Иначе курсор остаётся в прошлом блоке и название товара печатается в его текст.
  else added?.querySelector<HTMLElement>('input:not([type=file]), textarea')?.focus({ preventScroll: true })
  added?.scrollIntoView({ block: 'center' })
  typed()
}

const preview = shallowRef<BlogArticle>()
const showPreview = ref(false)
const blocked = computed(() => !ready.value || busy.value || uploads.value > 0 || locked.value)

/** Незаконченные блоки сервер молча отбросил бы: говорим о них до публикации. */
function unfinished() {
  if (coverError.value || holder.value?.querySelector('.be-failed')) {
    return 'Не все фото загрузились. Повторите загрузку или удалите блок.'
  }
  const inputs = [...holder.value?.querySelectorAll<HTMLInputElement>('.be-video-url') ?? []]
  return inputs.some(input => input.value.trim()) ? 'Нажмите «Вставить видео» или удалите блок с видео.' : ''
}

async function run(action: () => Promise<string>) {
  if (blocked.value) return
  busy.value = true
  message.value = ''
  try {
    message.value = await queue.exclusive(action)
  } catch (error) {
    const kind = errorKind(error)
    if (kind === 'invalid') tab.value = errors.value.products ? 'links' : 'text'
    message.value = kind === 'invalid' ? 'Проверьте отмеченные места.' : 'Не получилось. Попробуйте ещё раз.'
  } finally {
    resetting = false
    busy.value = false
  }
}

function openPreview() {
  return run(async () => {
    preview.value = await request<BlogArticle>(`${path}preview/`)
    showPreview.value = true
    return ''
  })
}

async function publish() {
  const problem = unfinished()
  if (problem) {
    tab.value = 'text'
    message.value = problem
    return
  }
  const first = !article.published
  await run(async () => {
    applyState(await act('publish'))
    errors.value = {}
    await refreshNuxtData('blog-state')
    return first ? 'Статья опубликована.' : 'Изменения опубликованы.'
  })
}

async function unpublish() {
  if (!await confirmation.value?.ask('Покупатели перестанут видеть статью. Текст останется в черновиках.', 'Снять с публикации')) return
  await run(async () => {
    applyState(await act('unpublish'))
    await refreshNuxtData('blog-state')
    return 'Статья снята с публикации.'
  })
}

async function discard() {
  if (!await confirmation.value?.ask('Вернуть последнюю опубликованную версию? Правки после неё пропадут.', 'Отменить правки')) return
  await run(async () => {
    const restored = await act<EditorArticle>('discard')
    resetting = true
    Object.assign(article, restored)
    links.value = pickLinks()
    linksKey.value++
    errors.value = {}
    coverError.value = ''
    await editor!.render({ blocks: toEditor(restored.blocks as StoredBlock[], restored.photos, restored.items) })
    await readBlocks()
    return 'Правки отменены.'
  })
}

function onBeforeUnload(event: BeforeUnloadEvent) {
  if (queue.hasUnsaved() || uploads.value) event.preventDefault()
}
onBeforeRouteLeave(async () => {
  if (uploads.value) {
    message.value = 'Дождитесь загрузки фото.'
    return false
  }
  try {
    await queue.flush()
    return true
  } catch {
    return await confirmation.value?.ask('Последние правки не сохранены. Уйти и потерять их?', 'Уйти') ?? true
  }
})

// Клавиатура телефона закрывает низ окна: поднимаем над ней панель блоков.
const keyboard = ref(0)
function onViewport() {
  const viewport = window.visualViewport
  if (viewport) keyboard.value = Math.max(0, Math.round(window.innerHeight - viewport.height - viewport.offsetTop))
}

onMounted(async () => {
  window.addEventListener('beforeunload', onBeforeUnload)
  window.addEventListener('focus', retryAfterLogin)
  window.visualViewport?.addEventListener('resize', onViewport)
  window.visualViewport?.addEventListener('scroll', onViewport)
  try {
    const { default: createEditor } = await import('~/editor/createEditor')
    if (disposed) return
    const src = (url: string) => variants.src(url, 'large')
    editor = createEditor({
      holder: holder.value!,
      blocks: toEditor(initial.blocks as StoredBlock[], initial.photos, initial.items),
      photo: {
        upload,
        src,
        queue(file) {
          waiting.set(++nextKey, file)
          return nextKey
        },
        take(key) {
          const file = waiting.get(key)
          waiting.delete(key)
          return file
        },
        find: id => article.photos.find(photo => photo.id === id),
        changed: blocksChanged,
      },
      video: {
        resolve: url => request<BlogVideo>('video/', { query: { url } }),
        changed: blocksChanged,
      },
      product: {
        search: (word, signal) => request<BlogItem[]>('products/', { query: { word }, signal }),
        src: url => variants.src(url, 'thumb'),
        changed: blocksChanged,
      },
      onChange: blocksChanged,
    })
    await editor.isReady
    if (disposed) return editor.destroy()
    // Отсчёт правок — от блоков в том виде, как их отдаёт сам редактор.
    await readBlocks()
    ready.value = true
    // Перенос и удаление блоков через меню не вызывают input.
    observer = new MutationObserver((records) => {
      const moved = records.some(record => [...record.addedNodes, ...record.removedNodes]
        .some(node => node instanceof HTMLElement && node.classList.contains('ce-block')))
      if (moved) void blocksChanged()
    })
    observer.observe(holder.value!, { childList: true, subtree: true })
  } catch {
    message.value = 'Редактор не загрузился. Проверьте связь и обновите страницу.'
  }
})
onBeforeUnmount(() => {
  disposed = true
  observer?.disconnect()
  queue.stop()
  if (ready.value) editor?.destroy()
  window.removeEventListener('beforeunload', onBeforeUnload)
  window.removeEventListener('focus', retryAfterLogin)
  window.visualViewport?.removeEventListener('resize', onViewport)
  window.visualViewport?.removeEventListener('scroll', onViewport)
})
</script>

<template>
  <div class="editor">
    <div class="editor-top">
      <div class="editor-bar editor-width">
        <NuxtLink :to="`${BLOG_PATH}editor/`" class="editor-back" aria-label="Мои статьи">
          <v-icon icon="mdi-chevron-left" size="24" /><span>Мои статьи</span>
        </NuxtLink>
        <p class="editor-state" role="status"><strong>{{ stateText.name }}</strong><span>{{ stateText.saved }}</span></p>
        <v-btn class="editor-outlined editor-preview" variant="outlined" :disabled="blocked" aria-label="Посмотреть" @click="openPreview">
          <v-icon icon="mdi-eye-outline" size="20" /><span>Посмотреть</span>
        </v-btn>
        <v-btn class="editor-publish" :disabled="blocked || (article.published && !article.has_draft && status === 'saved')" :loading="busy" @click="publish">
          Опубликовать
        </v-btn>
        <v-menu v-if="article.published">
          <template #activator="{ props: menu }">
            <v-btn v-bind="menu" icon="mdi-dots-vertical" variant="text" aria-label="Другие действия" :disabled="blocked" />
          </template>
          <v-list>
            <v-list-item :href="`${BLOG_PATH}${article.slug}/`" target="_blank" title="Открыть на сайте" />
            <v-list-item v-if="article.has_draft" title="Отменить правки" @click="discard" />
            <v-list-item title="Снять с публикации" @click="unpublish" />
          </v-list>
        </v-menu>
      </div>
      <div class="editor-tabs" role="tablist" aria-label="Части редактора">
        <button type="button" role="tab" :aria-selected="tab === 'text'" @click="tab = 'text'">Текст</button>
        <button type="button" role="tab" :aria-selected="tab === 'links'" @click="tab = 'links'">Где показывать</button>
      </div>
      <p v-if="trouble" class="editor-trouble editor-width" role="alert">
        {{ trouble }} <a v-if="status === 'denied'" href="/login/" target="_blank">Войти</a>
      </p>
      <p v-else-if="message" class="editor-message editor-width" role="status">
        {{ message }}
        <a v-if="article.published && !article.has_draft" :href="`${BLOG_PATH}${article.slug}/`" target="_blank">Открыть на сайте</a>
      </p>
    </div>

    <div class="editor-columns editor-width" :inert="!ready || busy">
      <main class="editor-text" :class="{ 'editor-hidden': tab !== 'text' }" :style="{ '--keyboard': `${keyboard}px` }">
        <div class="editor-cover" :class="{ 'editor-cover--empty': !cover }">
          <BlogPhoto v-if="cover" :image="cover" preset="large" alt="Обложка статьи" eager />
          <input ref="coverInput" type="file" hidden :accept="PHOTO_TYPES.join(',')" @change="setCover(($event.target as HTMLInputElement).files?.[0])">
          <v-btn class="editor-outlined" variant="outlined" prepend-icon="mdi-image-outline" :loading="Boolean(coverFile) && !coverError" @click="coverInput?.click()">
            {{ cover ? 'Заменить обложку' : 'Добавить обложку' }}
          </v-btn>
        </div>
        <p v-if="coverError || errors.cover" class="text-error" role="alert">
          {{ coverError || errors.cover }}
          <button v-if="coverError" type="button" class="editor-link" @click="setCover(coverFile)">Повторить</button>
        </p>
        <v-textarea
          v-model="article.title" class="editor-title" variant="plain" rows="1" auto-grow maxlength="255"
          placeholder="Заголовок статьи" aria-label="Заголовок" :error-messages="errors.title" hide-details="auto"
          @update:model-value="typed" @keydown.enter.prevent
        />
        <v-textarea
          v-model="article.description" class="editor-description" variant="plain" rows="1" auto-grow maxlength="300"
          placeholder="О чём статья — одно-два предложения для ленты и поиска" aria-label="Краткое описание"
          hide-details @update:model-value="typed" @keydown.enter.prevent
        />
        <p v-if="errors.blocks" class="text-error" role="alert">{{ errors.blocks }}</p>
        <div ref="holder" class="editor-blocks" @input="typed" />
        <div class="editor-tools" role="toolbar" aria-label="Добавить блок">
          <button v-for="item in tools" :key="item.type" type="button" @mousedown.prevent @click="insert(item.type)">
            <v-icon :icon="item.icon" size="20" aria-hidden="true" />{{ item.label }}
          </button>
        </div>
      </main>
      <BlogEditorLinks
        :key="linksKey" v-model="links" class="editor-links" :class="{ 'editor-hidden': tab !== 'links' }"
        :options="article.options" :items="article.items" :blocks="blocks" :error="errors.products"
      />
    </div>

    <v-dialog v-model="showPreview" fullscreen aria-label="Просмотр статьи">
      <div class="preview">
        <div class="preview-bar">
          <strong>Так статью увидит покупатель</strong>
          <v-btn icon="mdi-close" variant="text" aria-label="Закрыть просмотр" @click="showPreview = false" />
        </div>
        <div class="storefront-container preview-content"><BlogView v-if="preview" :article="preview" /></div>
      </div>
    </v-dialog>
    <BlogEditorConfirm ref="confirmation" />
  </div>
</template>

<style scoped>
.editor {
  --app-header-height: 72px;
}

.editor-width {
  width: 100%;
  max-width: 1200px;
  padding-inline: 20px;
  margin-inline: auto;
}

.editor-top {
  position: sticky;
  top: 0;
  z-index: 20;
  border-bottom: 1px solid rgb(var(--v-border-color));
  background: rgb(var(--v-theme-surface));
}

.editor-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  min-height: 68px;
}

.editor-back {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 44px;
  color: inherit;
  font-size: 0.875rem;
  font-weight: 600;
  text-decoration: none;
}

.editor-state {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  gap: 0 4px;
  min-width: 0;
  padding-left: 10px;
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
}

.editor-state strong {
  font-weight: 500;
}

.editor-state strong::after {
  content: ',';
}

.editor-bar .v-btn:not(.v-btn--icon),
.editor-cover .v-btn {
  height: 44px;
  border-radius: 10px;
  font-weight: 700;
}

.editor-preview .v-icon {
  margin-right: 8px;
}

.editor-publish {
  background: #365edc;
  box-shadow: none;
  color: #fff;
}

.editor-outlined {
  border-color: rgb(var(--v-theme-primary));
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-primary-darken));
}

.editor-tabs {
  display: none;
}

.editor-trouble,
.editor-message {
  padding-block: 10px;
  font-size: 0.875rem;
  line-height: 1.5;
}

.editor-trouble {
  max-width: none;
  background: rgb(var(--v-theme-error));
  color: rgb(var(--v-theme-on-error));
  text-align: center;
}

.editor-trouble a {
  color: inherit;
  font-weight: 700;
}

.editor-message a,
.editor-link {
  color: rgb(var(--v-theme-primary-darken));
  font-weight: 700;
}

.editor-columns {
  display: grid;
  grid-template-columns: minmax(0, 760px) minmax(300px, 370px);
  gap: 40px;
  align-items: start;
  justify-content: space-between;
  padding-block: 28px 56px;
}

/* Слева от текста Editor.js ставит кнопки блока. */
.editor-text {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}

.editor-cover {
  position: relative;
}

.editor-cover img {
  display: block;
  width: 100%;
  height: auto;
  border-radius: 16px;
  background: rgb(var(--v-theme-chip));
  aspect-ratio: 16 / 9;
  object-fit: cover;
}

.editor-cover .v-btn {
  position: absolute;
  right: 12px;
  bottom: 12px;
}

.editor-cover--empty {
  display: grid;
  min-height: 180px;
  place-items: center;
  border: 1.5px dashed rgb(var(--v-theme-primary));
  border-radius: 16px;
}

.editor-cover--empty .v-btn {
  position: static;
}

.editor-title :deep(textarea) {
  font-size: clamp(1.5625rem, 3.6vw, 2.125rem);
  font-weight: 800;
  line-height: 1.2;
}

.editor-description :deep(textarea) {
  font-size: 1rem;
  line-height: 1.6;
}

.editor-title :deep(textarea),
.editor-description :deep(textarea) {
  padding-top: 4px;
  opacity: 1;
  mask-image: none;
}

.editor-blocks {
  font-size: 1.0625rem;
  overflow-wrap: anywhere;
}

.editor-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  padding: 6px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-surface));
}

.editor-tools button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
  min-height: 44px;
  padding: 0 12px;
  border-radius: 8px;
  font-size: 0.8125rem;
  font-weight: 600;
}

.editor-tools button:hover {
  background: rgb(var(--v-theme-chip));
}

.editor-links {
  position: sticky;
  top: 88px;
}

.preview {
  height: 100%;
  overflow-y: auto;
  background: rgb(var(--v-theme-background));
  color: rgb(var(--v-theme-on-background));
}

.preview-bar {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  min-height: 56px;
  padding: 4px 8px 4px 20px;
  border-bottom: 1px solid rgb(var(--v-border-color));
  background: rgb(var(--v-theme-surface));
}

.preview-content {
  max-width: 1200px;
  padding: 24px 20px 56px;
  margin-inline: auto;
}

@media (width >= 960px) {
  .editor-tools {
    position: sticky;
    bottom: 12px;
    z-index: 4;
  }
}

@media (width < 960px) {
  .editor-hidden {
    display: none;
  }

  .editor-bar {
    flex-wrap: wrap;
    gap: 6px;
    padding: 8px 12px 0 4px;
  }

  .editor-back span,
  .editor-preview span {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }

  .editor-back {
    justify-content: center;
    width: 40px;
    margin-right: auto;
  }

  .editor-preview {
    min-width: 44px;
    padding: 0;
  }

  .editor-preview .v-icon {
    margin: 0;
  }

  /* Своя строка под кнопками: рядом с ними состояние не помещается. */
  .editor-state {
    flex: 1 0 100%;
    order: 1;
    padding: 0 8px 8px;
    font-size: 0.8125rem;
    line-height: 1.35;
  }

  .editor-publish {
    padding-inline: 14px;
  }

  .editor-tabs {
    display: grid;
    grid-template-columns: 1fr 1fr;
    border-top: 1px solid rgb(var(--v-border-color));
  }

  .editor-tabs button {
    min-height: 46px;
    border-bottom: 2px solid transparent;
    color: rgb(var(--v-theme-muted));
    font-size: 0.875rem;
    font-weight: 600;
  }

  .editor-tabs [aria-selected='true'] {
    border-color: rgb(var(--v-theme-primary));
    color: rgb(var(--v-theme-primary-darken));
    font-weight: 700;
  }

  .editor-columns {
    display: block;
    padding: 0;
  }

  .editor-text {
    padding: 16px 12px calc(110px + env(safe-area-inset-bottom) + var(--keyboard));
  }

  .editor-links {
    position: static;
  }

  .editor-tools {
    position: fixed;
    inset: auto 0 var(--keyboard);
    z-index: 15;
    display: grid;
    grid-template-columns: repeat(6, minmax(0, 1fr));
    gap: 0;
    padding: 6px 4px calc(6px + env(safe-area-inset-bottom));
    border-width: 1px 0 0;
    border-radius: 0;
  }

  .editor-tools button {
    flex-direction: column;
    gap: 3px;
    min-height: 52px;
    padding: 0;
    font-size: 0.65625rem;
  }

  /* Меню блока открывается снизу экрана, на месте панели. */
  .editor-text:has(.ce-popover--opened:not(.ce-popover--inline)) .editor-tools {
    display: none;
  }

  .editor-blocks {
    font-size: 1rem;
  }
}
</style>
