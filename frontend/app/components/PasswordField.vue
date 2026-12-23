<script setup lang="ts">
/** Поле пароля с кнопкой «показать»: одно на все формы входа, регистрации и смены пароля. */
defineOptions({ inheritAttrs: false })
const model = defineModel<string>({ default: '' })

const visible = ref(false)
const field = useTemplateRef<{ focus: () => void }>('field')

defineExpose({
  focus: () => field.value?.focus(),
  hide: () => { visible.value = false },
})
</script>

<template>
  <v-text-field
    ref="field"
    v-bind="$attrs"
    v-model="model"
    :type="visible ? 'text' : 'password'"
    autocapitalize="off"
    autocorrect="off"
    spellcheck="false"
  >
    <template #append-inner>
      <!-- mousedown.prevent: курсор остаётся в поле, на телефоне не прячется клавиатура. -->
      <v-btn
        :icon="visible ? 'mdi-eye-off-outline' : 'mdi-eye-outline'"
        :aria-label="visible ? 'Скрыть пароль' : 'Показать пароль'"
        :title="visible ? 'Скрыть пароль' : 'Показать пароль'"
        variant="text" size="small" density="comfortable"
        @mousedown.prevent
        @click.stop="visible = !visible"
      />
    </template>
  </v-text-field>
</template>
