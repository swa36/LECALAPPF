/** Сколько ждём Яндекс Карты: заблокированная часть скрипта иначе оставляет вечную загрузку. */
export const MAP_TIMEOUT_MS = 12_000

export function withTimeout<T>(promise: Promise<T>, ms: number): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new Error('timeout')), ms)
  })
  return Promise.race([promise, timeout]).finally(() => clearTimeout(timer))
}

/**
 * Почему карты может не быть. Firefox в строгом режиме и приватных вкладках блокирует весь
 * yandex.ru как трекер, вместе с api-maps.yandex.ru.
 */
export function mapBlockedHint(userAgent: string): string {
  return /Firefox\/|FxiOS\//.test(userAgent)
    ? 'Похоже, её заблокировала защита Firefox. Нажмите на щит рядом с адресом сайта, отключите защиту для этого сайта и обновите страницу.'
    : 'Возможно, её заблокировало расширение браузера или прервалась связь.'
}
