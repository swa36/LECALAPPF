<script setup lang="ts">
/** Шаг оформления: номер на пунктирной линии, открытая карточка, свёрнутая строка с «Изменить» или серый заголовок. */
const props = defineProps<{
  number: number
  title: string
  state: 'open' | 'done' | 'locked'
  /** Свёрнутый шаг: что уже выбрано. */
  summary?: string
  /** Ещё не открытый шаг: что в нём будет. */
  preview?: string
  last?: boolean
}>()
defineEmits<{ edit: [] }>()

const uid = useId()
const titleId = `${uid}-title`
</script>

<template>
  <li class="step" :class="[`step--${props.state}`, { 'step--last': last }]">
    <div class="step-rail" aria-hidden="true">
      <span class="step-node">
        <v-icon v-if="state === 'done'" icon="mdi-check" size="18" />
        <template v-else>{{ number }}</template>
      </span>
      <span v-if="!last" class="step-line" />
    </div>
    <section class="step-body" :aria-labelledby="titleId">
      <!-- Содержимое шага не размонтируется: выбранный город, пункты и карта сохраняются, пока шаг свёрнут. -->
      <div :class="state === 'open' ? 'step-card' : 'step-flat'">
        <div class="step-head" :class="{ 'step-head--compact': state !== 'open' }">
          <h3 :id="titleId" class="step-title" :class="{ 'step-title--compact': state !== 'open', 'step-title--muted': state === 'locked' }">{{ title }}</h3>
          <v-btn
            v-if="state === 'done'" variant="text" size="small" color="primary-darken" class="step-edit"
            :aria-label="`Изменить: ${title}`" @click="$emit('edit')"
          >
            Изменить
          </v-btn>
          <slot v-else-if="state === 'open'" name="action" />
        </div>
        <p v-if="state === 'done' && summary" class="step-summary">{{ summary }}</p>
        <p v-else-if="state === 'locked' && preview" class="step-summary">{{ preview }}</p>
        <div v-show="state === 'open'">
          <slot />
        </div>
      </div>
    </section>
  </li>
</template>

<style scoped>
.step {
  display: grid;
  grid-template-columns: 32px minmax(0, 1fr);
  column-gap: 16px;
  /* Прокрутка к шагу не прячет его заголовок под закреплённой шапкой. */
  scroll-margin-top: calc(var(--app-header-height, 72px) + 16px);
}

.step-rail {
  display: flex;
  flex-direction: column;
  align-items: center;
}

.step-node {
  display: grid;
  box-sizing: border-box;
  flex: none;
  width: 32px;
  height: 32px;
  place-items: center;
  border: 2px solid rgb(var(--v-border-color));
  border-radius: 50%;
  background: rgb(var(--v-theme-surface));
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
  font-weight: 800;
}

.step--open .step-node {
  border-color: rgb(var(--v-theme-primary));
  background: rgb(var(--v-theme-primary));
  color: #fff;
}

.step--done .step-node {
  border-color: rgb(var(--v-theme-success));
  background: rgb(var(--v-theme-success));
  color: #fff;
}

/* Пунктир между шагами — «линия реза», как у цены в кнопке покупки. */
.step-line {
  flex: 1;
  min-height: 16px;
  margin: 6px 0;
  border-left: 2px dashed rgb(var(--v-border-color));
}

.step-body {
  min-width: 0;
  padding-bottom: 20px;
}

.step--last .step-body {
  padding-bottom: 0;
}

.step-card {
  padding: 4px 24px 24px;
  border: 1px solid rgb(var(--v-border-color));
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
  box-shadow: 0 6px 24px rgba(var(--v-theme-primary), 0.08);
}

.step-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 4px 12px;
  min-height: 44px;
  margin-bottom: 8px;
}

.step-head--compact {
  min-height: 32px;
  margin-bottom: 0;
}

.step-title {
  font-size: 1.125rem;
  font-weight: 750;
  line-height: 1.3;
}

.step-title--compact {
  display: flex;
  align-items: center;
  min-height: 32px;
  font-size: 1.0625rem;
}

.step-title--muted {
  color: rgb(var(--v-theme-muted));
}

.step-edit {
  margin-inline-end: -8px;
  letter-spacing: normal;
}

.step-summary {
  color: rgb(var(--v-theme-muted));
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}

@media (max-width: 599px) {
  .step {
    grid-template-columns: 28px minmax(0, 1fr);
    column-gap: 10px;
  }

  .step-node {
    width: 28px;
    height: 28px;
  }

  .step-card {
    padding: 4px 14px 18px;
  }
}
</style>
