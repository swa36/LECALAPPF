<script setup lang="ts">
import type { ListQuery } from '~/utils/listQuery'

type Ordering = ListQuery['ordering']

defineProps<{ modelValue: Ordering }>()
defineEmits<{ 'update:modelValue': [ordering: Ordering] }>()

const options: { value: Ordering; title: string }[] = [
  { value: 'name', title: 'По названию' },
  { value: 'price', title: 'Дешевле' },
  { value: '-price', title: 'Дороже' },
]
</script>

<template>
  <v-select
    :model-value="modelValue"
    :items="options"
    label="Сортировка"
    variant="outlined"
    density="compact"
    color="primary"
    hide-details
    @update:model-value="$emit('update:modelValue', $event)"
  />
</template>
