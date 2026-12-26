<script setup lang="ts">
/** Текст отзыва в три строки. Не поместился — «Читать полностью» с подсказкой, где он весь. */
const props = defineProps<{ text: string }>()

const paragraph = ref<HTMLElement | null>(null)
const row = ref<HTMLElement | null>(null)
const clipped = ref(false)
const open = ref(false)
let observer: ResizeObserver | undefined

function updateClipped() {
  if (paragraph.value) clipped.value = paragraph.value.scrollHeight > paragraph.value.clientHeight + 1
}

onMounted(() => {
  updateClipped()
  // Со своим шрифтом строки переносятся иначе, а размер абзаца не меняется.
  document.fonts?.ready.then(updateClipped)
  if (paragraph.value && 'ResizeObserver' in window) {
    observer = new ResizeObserver(updateClipped)
    observer.observe(paragraph.value)
  }
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.text, updateClipped, { flush: 'post' })
</script>

<template>
  <div class="clamped">
    <p ref="paragraph" class="clamped-text">{{ text }}</p>
    <!-- Подсказка встаёт по центру строки, то есть ровно над карточкой, а не над ссылкой. -->
    <div ref="row" class="clamped-row">
      <v-tooltip
        v-if="clipped"
        v-model="open"
        class="clamped-tooltip"
        :target="row ?? undefined"
        location="top"
        max-width="376"
        :offset="0"
        :close-delay="150"
        :eager="false"
        interactive
      >
        <template #activator="{ props: activator }">
          <!-- На телефоне наведения нет: подсказку открывает нажатие. -->
          <button v-bind="activator" type="button" class="clamped-more" @click="open = true">Читать полностью</button>
        </template>
        <div class="clamped-full">{{ text }}</div>
      </v-tooltip>
    </div>
  </div>
</template>

<style scoped>
/* Высота одна у всех отзывов: три строки и место под «Читать полностью», даже если текст короче. */
.clamped {
  --line: 1.40625rem;
  height: calc(var(--line) * 3 + 28px);
  flex-shrink: 0;
}

.clamped-text {
  display: -webkit-box;
  overflow: hidden;
  max-height: calc(var(--line) * 3);
  font-size: 0.9375rem;
  line-height: var(--line);
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 3;
}

.clamped-row {
  height: 28px;
}

.clamped-more {
  height: 100%;
  padding: 0;
  border: 0;
  background: none;
  color: rgb(var(--v-theme-primary-darken));
  cursor: pointer;
  font-size: 0.8125rem;
  font-weight: 600;
}

.clamped-more:hover {
  text-decoration: underline;
}

.clamped-more:focus-visible {
  border-radius: 4px;
  outline: 2px solid rgb(var(--v-theme-primary-darken));
  outline-offset: 2px;
}

.clamped-tooltip :deep(.v-overlay__content) {
  padding: 0;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 12px;
  background: rgb(var(--v-theme-chip));
  box-shadow: 0 8px 28px rgb(0 0 0 / 18%);
  color: rgb(var(--v-theme-on-surface));
}

.clamped-full {
  overflow-y: auto;
  max-height: min(320px, 50vh);
  padding: 14px 16px;
  font-size: 0.9375rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
  white-space: pre-line;
}
</style>
