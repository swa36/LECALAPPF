<script setup lang="ts" generic="T extends { id: number }">
/** Поле поиска, найденное и выбранное. Вид строки задаёт слот. */
const props = defineProps<{
  title: string
  placeholder: string
  path: string
  selected: T[]
  /** Показать варианты сразу при фокусе: список короткий. */
  eager?: boolean
}>()
const emit = defineEmits<{ add: [row: T], remove: [row: T] }>()
const { request } = useBlogEditorApi()
const id = useId()
const word = ref('')
const focused = ref(false)
const rows = shallowRef<T[]>([])
const note = ref('')
const box = useTemplateRef<HTMLElement>('box')
const key = (row: T) => `${(row as { kind?: string }).kind ?? ''}:${row.id}`
const offered = computed(() => rows.value.filter(row => !props.selected.some(item => key(item) === key(row))))

watch([word, focused], ([value], _, onCleanup) => {
  const query = value.trim()
  if (!focused.value || (!query && !props.eager)) {
    rows.value = []
    note.value = ''
    return
  }
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const found = await request<T[]>(props.path, { query: { word: query }, signal: controller.signal })
      if (controller.signal.aborted) return
      rows.value = found
      note.value = found.length ? '' : 'Ничего не найдено'
    } catch {
      if (!controller.signal.aborted) note.value = 'Не удалось выполнить поиск'
    }
  }, query ? 300 : 0)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
})

function add(row: T) {
  emit('add', row)
  word.value = ''
  focused.value = false
}

function onFocusOut(event: FocusEvent) {
  if (!box.value?.contains(event.relatedTarget as Node | null)) focused.value = false
}
</script>

<template>
  <div class="picker">
    <label :for="id">{{ title }}</label>
    <div ref="box" class="picker-search" @focusout="onFocusOut" @keydown.esc="focused = false">
      <input
        :id="id" v-model="word" type="text" :placeholder="placeholder" autocomplete="off"
        @focus="focused = true" @input="focused = true"
      >
      <!-- tabindex: Safari не даёт кнопкам фокус по клику, и список закрылся бы раньше выбора. -->
      <ul v-if="focused && offered.length" class="picker-options" tabindex="-1">
        <li v-for="row in offered" :key="key(row)">
          <button type="button" tabindex="0" @click="add(row)"><slot :row="row" /></button>
        </li>
      </ul>
    </div>
    <p v-if="note && focused" role="status">{{ note }}</p>
    <div v-for="row in selected" :key="key(row)" class="picker-selected">
      <span><slot :row="row" /></span>
      <button type="button" :aria-label="`Убрать: ${title}`" @click="emit('remove', row)">
        <v-icon icon="mdi-close" size="18" />
      </button>
    </div>
  </div>
</template>

<style scoped>
.picker {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  font-size: 0.875rem;
}

.picker label {
  font-weight: 700;
}

.picker p {
  color: rgb(var(--v-theme-muted));
}

.picker-search {
  position: relative;
}

.picker input {
  width: 100%;
  min-height: 44px;
  padding: 0 12px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-background));
  color: inherit;
  font-size: 1rem;
}

.picker input::placeholder {
  color: rgb(var(--v-theme-muted));
  opacity: 1;
}

.picker input:focus-visible {
  border-color: rgb(var(--v-theme-primary));
  outline: 1px solid rgb(var(--v-theme-primary));
}

.picker-options {
  position: absolute;
  inset: calc(100% + 4px) 0 auto;
  z-index: 5;
  max-height: 290px;
  padding: 4px;
  overflow-y: auto;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 10px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 12px 32px rgb(0 0 0 / 18%);
  list-style: none;
}

.picker-options button {
  width: 100%;
  min-height: 44px;
  padding: 6px 8px;
  border-radius: 8px;
  line-height: 1.35;
  text-align: left;
}

.picker-options button:hover,
.picker-options button:focus-visible {
  background: rgb(var(--v-theme-chip));
}

.picker-selected {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  min-height: 44px;
  padding: 4px 0 4px 12px;
  border: 1px solid rgb(var(--v-theme-primary));
  border-radius: 10px;
  background: rgba(var(--v-theme-primary), 0.12);
  font-weight: 600;
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.picker-selected button {
  flex: none;
  width: 44px;
  height: 36px;
}
</style>
