<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { slugSegment } from '~/utils/routeSlug'
import { isTopLevelPage, staticPagePath } from '~/utils/staticPages'

definePageMeta({
  middleware: (to) => {
    if (to.params.slug === 'home') return navigateTo('/', { redirectCode: 301, replace: true })
    const slug = to.params.slug
    if (typeof slug === 'string' && isTopLevelPage(slug)) {
      return navigateTo(staticPagePath(slug), { redirectCode: 301, replace: true })
    }
  },
})

const slug = slugSegment(useRoute().params.slug)
const page = await useApiPage<components['schemas']['PageDetail']>(
  'info-page',
  '/api/v1/pages/' + slug + '/',
)
</script>

<template>
  <StaticPageContent v-if="page" :page="page" />
</template>
