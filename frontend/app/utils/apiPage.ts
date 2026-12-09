/** Ограничение ожидания ответа Django: подвисший API даёт 503, а не зависшую страницу. */
export const API_TIMEOUT_MS = { server: 5_000, client: 15_000 } as const

/** При SSR повторы ofetch удваивают ожидание подвисшего API: на сервере не повторяем. */
export const API_RETRY = { server: 0, client: 1 } as const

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
