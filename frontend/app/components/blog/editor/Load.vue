<script setup lang="ts" generic="T">
import { errorKind } from '~/editor/errors'

/** Загружает данные редактора и объясняет, почему их нет. */
const props = defineProps<{ path: string }>()
const { request } = useBlogEditorApi()
const data = shallowRef<T>()
const problem = ref('')

async function load() {
  problem.value = ''
  try {
    data.value = await request<T>(props.path)
  } catch (error) {
    problem.value = {
      denied: 'Вход истёк. Войдите снова.',
      forbidden: 'У вас нет доступа к редактору статей.',
      missing: 'Статья не найдена. Возможно, её удалили.',
    }[errorKind(error) as string] ?? 'Не удалось загрузить данные.'
  }
}
onMounted(load)
</script>

<template>
  <slot v-if="data" :data="data" :reload="load" />
  <div v-else class="load">
    <template v-if="problem">
      <p role="alert">{{ problem }}</p>
      <v-btn color="primary-darken" variant="outlined" height="44" @click="load">Повторить</v-btn>
      <NuxtLink to="/blog/">К статьям</NuxtLink>
    </template>
    <v-progress-circular v-else indeterminate color="primary" aria-label="Загружаем" />
  </div>
</template>

<style scoped>
.load {
  display: grid;
  gap: 16px;
  justify-items: center;
  padding: 80px 16px;
  text-align: center;
}

.load a {
  color: rgb(var(--v-theme-primary-darken));
}
</style>
