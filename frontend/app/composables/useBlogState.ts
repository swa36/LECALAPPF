import type { components } from '~/types/api'

/** Есть ли опубликованные статьи и какая последняя: меню, подвал, плитка на главной. */
export function useBlogState() {
  const api = useStorefrontApi()

  return useAsyncData(
    'blog-state',
    () => api.get<components['schemas']['BlogState']>('/api/v1/blog/state/'),
    { dedupe: 'defer' },
  )
}
