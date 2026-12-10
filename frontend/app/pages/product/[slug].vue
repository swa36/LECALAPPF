<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { slugSegment } from '~/utils/routeSlug'

const { params } = useRoute()
const slug = slugSegment(params.slug)
const apiPath = `/api/v1/products/${slug}/`
const page = await useApiPage<components['schemas']['ProductDetail']>(apiPath, apiPath, { ogType: 'product' })
</script>

<template>
  <ProductDetail v-if="page" :detail="page" />
</template>
