<script setup lang="ts">
import cyrillic from '@fontsource-variable/montserrat/files/montserrat-cyrillic-wght-normal.woff2?url'
import latin from '@fontsource-variable/montserrat/files/montserrat-latin-wght-normal.woff2?url'

useHead({
  link: [cyrillic, latin].map(href => ({
    rel: 'preload', as: 'font', type: 'font/woff2', crossorigin: 'anonymous' as const, href,
  })),
})
</script>

<template>
  <NuxtLayout>
    <NuxtPage />
  </NuxtLayout>
</template>
