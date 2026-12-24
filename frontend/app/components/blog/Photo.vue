<script setup lang="ts">
import type { components } from '~/types/api'
import type { ImagePreset } from '~/utils/imageVariant'

/** Фото статьи: уменьшенная копия, а если она не загрузилась — оригинал. */
defineProps<{
  image: components['schemas']['BlogImage']
  preset: ImagePreset
  alt?: string
  eager?: boolean
}>()
const variants = useImageVariants()
</script>

<template>
  <img
    :src="variants.src(image.url, preset)"
    :width="image.width"
    :height="image.height"
    :alt="alt ?? ''"
    :loading="eager ? 'eager' : 'lazy'"
    :fetchpriority="eager ? 'high' : undefined"
    @error="variants.retry(image.url, preset)"
  >
</template>
