<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'

const { params } = useRoute()
const slug = encodeURIComponent(String(params.slug))
const apiPath = `/api/v1/products/${slug}/`
const page = await useApiPage<components['schemas']['ProductDetail']>(apiPath, apiPath)
</script>

<template>
  <ProductDetail v-if="page" :detail="page" />
</template>
