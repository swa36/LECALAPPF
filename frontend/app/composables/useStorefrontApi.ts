import { API_RETRY, API_TIMEOUT_MS, retryDroppedConnection } from '~/utils/apiPage'
import { csrfHeader } from '~/utils/csrf'

type ApiQuery = Record<string, string | number | undefined>

type ApiRequestOptions = {
  method?: 'GET' | 'HEAD' | 'OPTIONS' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'
  query?: ApiQuery
  body?: object | string
  /** Без повтора: когда ответ об ошибке уже окончательный (сервер сам ждал внешнюю службу). */
  noRetry?: boolean
  /** Своё время ожидания, мс: загрузка фото дольше обычного запроса, блок-дополнение ждать не стоит. */
  timeout?: number
  signal?: AbortSignal
}

export function useStorefrontApi() {
  const { apiInternalUrl } = useRuntimeConfig()
  const baseURL = import.meta.server ? apiInternalUrl : ''
  const requestHeaders = import.meta.server ? useRequestHeaders(['cookie']) : undefined

  if (import.meta.server) {
    // У страницы и данных в её SSR-ответе может быть цена покупателя.
    const vary = useResponseHeader('Vary')
    const fields = String(vary.value ?? '').split(',').map(field => field.trim()).filter(Boolean)
    if (!fields.some(field => field === '*' || field.toLowerCase() === 'cookie')) {
      vary.value = [...fields, 'Cookie'].join(', ')
    }
  }

  function request<T>(path: string, {
    method = 'GET', query, body, noRetry = false, timeout, signal,
  }: ApiRequestOptions = {}): Promise<T> {
    const params = Object.fromEntries(
      Object.entries(query ?? {}).filter(([, value]) => value !== undefined && value !== ''),
    )

    const send = () => $fetch<T>(path, {
      baseURL,
      method,
      body,
      query: params,
      credentials: import.meta.client ? 'include' : undefined,
      headers: import.meta.client && method !== 'GET' ? csrfHeader(document.cookie) : requestHeaders,
      signal,
      timeout: timeout ?? (import.meta.server ? API_TIMEOUT_MS.server : API_TIMEOUT_MS.client),
      retry: import.meta.client && method === 'GET' && !noRetry ? API_RETRY.client : API_RETRY.server,
    }) as Promise<T>

    return import.meta.server && method === 'GET' ? retryDroppedConnection(send) : send()
  }

  return {
    request,
    get<T>(path: string, query?: ApiQuery): Promise<T> {
      return request<T>(path, { query })
    },
  }
}
