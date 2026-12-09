<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { pageErrorTitles } from '~/utils/apiError'
import { slugSegment } from '~/utils/routeSlug'
import { isTopLevelPage } from '~/utils/staticPages'

definePageMeta({
  middleware: (to) => {
    const slug = to.params.staticPage
    if (typeof slug !== 'string' || !isTopLevelPage(slug)) {
      throw createError({ statusCode: 404, message: pageErrorTitles[404], fatal: true })
    }
  },
})

const slug = slugSegment(useRoute().params.staticPage)
const page = await useApiPage<components['schemas']['PageDetail']>(
  'info-page',
  '/api/v1/pages/' + slug + '/',
)
</script>

<template>
  <StaticPageContent v-if="page" :page="page" />
</template>
