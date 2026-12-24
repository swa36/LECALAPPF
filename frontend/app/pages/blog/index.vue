<script setup lang="ts">
import { useApiPage } from '~/composables/useApiPage'
import type { components } from '~/types/api'
import { BLOG_PATH, BLOG_TITLE, feedFilter } from '~/utils/blog'
import { breadcrumbJsonLd, jsonLdScripts } from '~/utils/jsonld'
import { listQueryFromRoute } from '~/utils/listQuery'

type Feed = components['schemas']['BlogFeed']

const route = useRoute()
const api = useStorefrontApi()
const { public: { siteUrl } } = useRuntimeConfig()
const apiPath = '/api/v1/blog/articles/'
const filter = computed(() => feedFilter(route.query))
const firstPage = computed(() => listQueryFromRoute(route.query).page)
const feed = await useApiPage<Feed>('blog', apiPath, {
  query: () => ({ ...filter.value, page: firstPage.value }), paginated: true,
})

// «Показать ещё» дописывает статьи, не меняя адрес.
const more = shallowRef<Feed[]>([])
watch(feed, () => { more.value = [] })
const loading = ref(false)
const failed = ref(false)
const last = computed(() => more.value.at(-1) ?? feed.value)
const articles = computed(() => {
  const all = [feed.value, ...more.value].flatMap(page => page?.results ?? [])
  // Пока читали ленту, могла выйти новая статья и сдвинуть страницы.
  return [...new Map(all.map(article => [article.id, article])).values()]
})
const nextPage = computed(() => last.value && last.value.page < last.value.pages ? last.value.page + 1 : null)

async function loadMore() {
  const current = feed.value
  if (!nextPage.value || loading.value) return
  loading.value = true
  failed.value = false
  try {
    const page = await api.get<Feed>(apiPath, { ...filter.value, page: nextPage.value })
    if (feed.value === current) more.value = [...more.value, page]
  } catch {
    failed.value = true
  } finally {
    loading.value = false
  }
}

const crumbs = [{ name: BLOG_TITLE, path: BLOG_PATH }]
useHead({ script: jsonLdScripts([breadcrumbJsonLd(crumbs, siteUrl)]) })
</script>

<template>
  <div v-if="feed" class="feed">
    <Breadcrumbs :items="crumbs" />
    <div class="feed-heading">
      <h1>{{ BLOG_TITLE }}</h1>
      <BlogEditButtons />
    </div>
    <BlogFilters :makes="feed.makes" :categories="feed.categories" :filter="filter" />

    <template v-if="articles.length">
      <BlogCard :article="articles[0]!" variant="lead" />
      <BlogGrid v-if="articles.length > 1" :articles="articles.slice(1)" />
      <div v-if="nextPage" class="feed-more">
        <p v-if="failed" role="alert">Не удалось загрузить статьи</p>
        <v-btn
          :href="$router.resolve({ path: BLOG_PATH, query: { ...filter, page: nextPage } }).href"
          color="primary"
          rounded="lg"
          variant="outlined"
          :loading="loading"
          @click.exact.prevent="loadMore"
        >
          {{ failed ? 'Повторить' : 'Показать ещё' }}
        </v-btn>
      </div>
    </template>
    <p v-else class="feed-empty">
      <template v-if="filter.make || filter.category">
        На эту тему статей пока нет. <NuxtLink :to="BLOG_PATH">Показать все</NuxtLink>
      </template>
      <template v-else>Статей пока нет.</template>
    </p>
  </div>
</template>

<style scoped>
.feed {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 20px;
}

.feed-heading {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
}

.feed-heading h1 {
  font-size: clamp(1.5rem, 3vw, 1.75rem);
  font-weight: 800;
  line-height: 1.25;
}

.feed-more {
  display: grid;
  justify-items: center;
  gap: 8px;
}

.feed-more .v-btn {
  height: 44px;
}

.feed-empty {
  padding: 24px;
  border-radius: 16px;
  background: rgb(var(--v-theme-surface));
}

.feed-empty a {
  color: rgb(var(--v-theme-primary-darken));
}
</style>
