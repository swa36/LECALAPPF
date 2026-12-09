import type { components } from '~/types/api'

export function useCategoriesTree() {
  const api = useStorefrontApi()

  return useAsyncData(
    'categories-tree',
    () => api.get<components['schemas']['CategoryTree'][]>('/api/v1/categories/'),
    { immediate: false, dedupe: 'defer' },
  )
}
