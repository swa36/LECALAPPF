<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { slugSegment } from '~/utils/routeSlug'

const { params } = useRoute()
const segments = [params.make, params.model, params.generation, params.product]
const apiPath = '/api/v1/cars/' + segments.map(slugSegment).join('/') + '/'
const page = await useApiPage<components['schemas']['LinkDetail']>(apiPath, apiPath, { ogType: 'product' })
</script>

<template>
  <ProductDetail v-if="page" :detail="page" />
</template>
