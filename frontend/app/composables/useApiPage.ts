import type { Ref } from 'vue'
import { toPageError } from '~/utils/apiError'
import { apiDataKey } from '~/utils/apiPage'
import { listQueryFromRoute } from '~/utils/listQuery'
import { pageSeo, paginatedCanonical, type SeoFields } from '~/utils/seo'

export async function useApiPage<T>(
  key: string,
  path: string | (() => string),
  { query, paginated = false }: {
    query?: () => Record<string, string | number | undefined>
    paginated?: boolean
  } = {},
): Promise<Ref<T | undefined>> {
  const nuxtApp = useNuxtApp()
  const { public: { siteUrl } } = useRuntimeConfig()
  const route = useRoute()
  const api = useStorefrontApi()
  const getPath = typeof path === 'string' ? () => path : path
  // Ключ следует за адресом: смена адреса — новая запись данных и новый запрос.
  const request = useAsyncData(() => apiDataKey(key, getPath()), () => api.get<T>(getPath(), query?.()), {
    watch: query ? [query] : undefined,
  })

  const seo = computed(() => {
    const rawSeo = (request.data.value as { seo?: SeoFields } | undefined)?.seo
    if (!rawSeo) return

    const canonical = paginated
      ? paginatedCanonical(rawSeo.canonical, listQueryFromRoute(route.query).page)
      : rawSeo.canonical
    return pageSeo({ ...rawSeo, canonical }, siteUrl)
  })
  useSeoMeta({
    title: () => seo.value?.title,
    description: () => seo.value?.description,
    robots: () => seo.value?.robots,
    ogTitle: () => seo.value?.title,
    ogDescription: () => seo.value?.description,
    ogUrl: () => seo.value?.ogUrl,
  })
  useHead(() => ({
    link: seo.value ? [{ rel: 'canonical', href: seo.value.canonical }] : [],
  }))

  async function handleError(err: unknown) {
    const { statusCode, redirect, message } = toPageError(err)
    if (redirect) {
      await nuxtApp.runWithContext(() => navigateTo(redirect, {
        redirectCode: statusCode,
        external: false,
        replace: true,
      }))
      return
    }
    throw createError({ statusCode, message, fatal: true })
  }

  // Регистрируем наблюдение в setup, а первую ошибку обрабатываем после ожидания запроса.
  let initialLoadDone = false
  if (import.meta.client) {
    watch(request.error, (error) => {
      if (initialLoadDone && error) return handleError(error)
    })
  }

  await request
  initialLoadDone = true
  if (request.error.value) await handleError(request.error.value)

  // При редиректе API не возвращает данные страницы.
  return request.data
}
