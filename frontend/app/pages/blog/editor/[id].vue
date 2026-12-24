<script setup lang="ts">
import type { EditorArticle } from '~/editor/types'

definePageMeta({
  layout: 'editor',
  middleware: 'account',
  key: route => route.path,
  validate: route => /^\d+$/.test(String(route.params.id)),
})
useHead({ title: 'Редактор статьи' })
const path = `articles/${useRoute().params.id}/`
</script>

<template>
  <ClientOnly>
    <BlogEditorLoad v-slot="{ data }" :path="path">
      <BlogEditorArticle :initial="(data as EditorArticle)" />
    </BlogEditorLoad>
  </ClientOnly>
</template>
