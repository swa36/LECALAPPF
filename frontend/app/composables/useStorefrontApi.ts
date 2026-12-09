import { API_RETRY, API_TIMEOUT_MS } from '~/utils/apiPage'

export function useStorefrontApi() {
  const { apiInternalUrl } = useRuntimeConfig()
  const baseURL = import.meta.server ? apiInternalUrl : ''

  return {
    get<T>(path: string, query?: Record<string, string | number | undefined>): Promise<T> {
      const params = Object.fromEntries(
        Object.entries(query ?? {}).filter(([, value]) => value !== undefined && value !== ''),
      )

      return $fetch<T>(path, {
        baseURL,
        query: params,
        timeout: import.meta.server ? API_TIMEOUT_MS.server : API_TIMEOUT_MS.client,
        retry: import.meta.server ? API_RETRY.server : API_RETRY.client,
      })
    },
  }
}
