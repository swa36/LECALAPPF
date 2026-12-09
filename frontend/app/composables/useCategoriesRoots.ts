import type { components } from '~/types/api'

export function useCategoriesRoots() {
  const api = useStorefrontApi()

  return useAsyncData(
    'categories-roots',
    () => api.get<components['schemas']['CategoryTree'][]>('/api/v1/categories/', { depth: 1 }),
    { immediate: false, dedupe: 'defer' },
  )
}
