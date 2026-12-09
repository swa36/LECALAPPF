import type { components } from '~/types/api'

export function usePagesMenu() {
  const api = useStorefrontApi()

  return useAsyncData(
    'pages-menu',
    () => api.get<components['schemas']['PageMenu'][]>('/api/v1/pages/'),
    { dedupe: 'defer' },
  )
}
