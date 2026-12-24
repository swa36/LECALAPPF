<script setup lang="ts">
/** Вопрос перед необратимым действием: if (await dialog.ask('Удалить?', 'Удалить')) … */
const open = ref(false)
const text = ref('')
const action = ref('')
let answer: ((value: boolean) => void) | undefined

function ask(question: string, actionText: string): Promise<boolean> {
  answer?.(false)
  text.value = question
  action.value = actionText
  open.value = true
  return new Promise((resolve) => { answer = resolve })
}

function reply(value: boolean) {
  answer?.(value)
  answer = undefined
  open.value = false
}

watch(open, (value) => { if (!value) reply(false) })
defineExpose({ ask })
</script>

<template>
  <v-dialog v-model="open" max-width="420" aria-label="Подтверждение">
    <v-card rounded="xl" class="pa-2">
      <v-card-text>{{ text }}</v-card-text>
      <v-card-actions>
        <v-spacer />
        <v-btn height="44" @click="reply(false)">Отмена</v-btn>
        <v-btn height="44" color="primary-darken" variant="tonal" @click="reply(true)">{{ action }}</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>
