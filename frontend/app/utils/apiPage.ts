import { apiResponseStatus } from './apiError.ts'

/** Ограничение ожидания ответа Django: подвисший API даёт 503, а не зависшую страницу. */
export const API_TIMEOUT_MS = { server: 5_000, client: 15_000 } as const

/** При SSR повторы ofetch удваивают ожидание подвисшего API: на сервере не повторяем. */
export const API_RETRY = { server: 0, client: 1 } as const

const DROPPED_RETRY_DELAYS_MS = [50, 200] as const

function isConnectionDropped(error: unknown): boolean {
  if (apiResponseStatus(error) !== undefined) return false
  return ![error, (error as { cause?: unknown } | undefined)?.cause]
    .some(item => ['TimeoutError', 'AbortError'].includes((item as { name?: string } | undefined)?.name ?? ''))
}

/**
 * Повтор GET-запроса при SSR, если соединение оборвалось без ответа. Воркеры gunicorn по очереди
 * перезапускаются (--max-requests), и запрос может уйти в закрывающееся соединение: без повтора
 * покупатель видит 503. Ответы с ошибкой и тайм-ауты не повторяем.
 */
export async function retryDroppedConnection<T>(send: () => Promise<T>): Promise<T> {
  for (const delay of DROPPED_RETRY_DELAYS_MS) {
    try {
      return await send()
    } catch (error) {
      if (!isConnectionDropped(error)) throw error
      await new Promise(resolve => setTimeout(resolve, delay))
    }
  }
  return send()
}

export function shouldLoadPageNavigation(statusCode?: number): boolean {
  return statusCode !== 503
}

/**
 * Ключ useAsyncData для страницы. Ключ обязан зависеть от адреса API: иначе при переходе
 * между страницами одного шаблона (/info/dostavka/ → /info/oplata/) Nuxt отдаёт старые данные.
 */
export function apiDataKey(key: string, path: string): string {
  return key === path ? key : `${key}:${path}`
}
