export function useStorefrontApi() {
  const { apiInternalUrl } = useRuntimeConfig()
  const baseURL = import.meta.server ? apiInternalUrl : ''

  return {
    get<T>(path: string, query?: Record<string, string | number | undefined>): Promise<T> {
      const params = Object.fromEntries(
        Object.entries(query ?? {}).filter(([, value]) => value !== undefined && value !== ''),
      )

      return $fetch<T>(path, { baseURL, query: params })
    },
  }
}
