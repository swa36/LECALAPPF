import type { components } from '~/types/api'

const ROOT = '/api/v1/blog/editor/'
// Фото с телефона по мобильной сети: обычных 15 секунд не хватает.
const UPLOAD_TIMEOUT_MS = 180_000

type Options = {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE'
  query?: Record<string, string>
  body?: object
  signal?: AbortSignal
}

export function useBlogEditorApi() {
  const api = useStorefrontApi()

  async function request<T>(path: string, { method = 'GET', ...options }: Options = {}): Promise<T> {
    // После входа Django меняет cookie сам; без неё запись отклонят.
    if (method !== 'GET' && !/(?:^|;\s*)csrftoken=/.test(document.cookie)) await api.get('/api/v1/account/csrf/')
    return api.request<T>(ROOT + path, {
      method,
      // Повторами управляет очередь сохранения.
      noRetry: true,
      timeout: options.body instanceof FormData ? UPLOAD_TIMEOUT_MS : undefined,
      ...options,
    })
  }

  return {
    request,
    create: () => request<components['schemas']['BlogEditorArticle']>('articles/', { method: 'POST' }),
  }
}
