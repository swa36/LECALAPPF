// Адреса с секретами (ссылка на оплату, токен заказа, ссылка сброса пароля) не должны попадать в Метрику.

/** Параметры запроса, которые несут секрет: токен оплаты, uid и token сброса пароля, корзина гостя из письма. */
export const SECRET_QUERY_PARAMS = ['token', 'uid', 'cart'] as const

const PAY_TOKEN_PATH = /^\/pay\/(?!hidden(?:\/|$))[^/]+/
const PAY_TOKEN_MASK = '/pay/hidden'
const ABSOLUTE_URL = /^[a-z][a-z\d+.-]*:/i

function queryKey(part: string) {
  const key = part.split('=', 1)[0] ?? ''
  try {
    return decodeURIComponent(key.replace(/\+/g, ' '))
  } catch {
    return key
  }
}

function isSecretParam(part: string) {
  return (SECRET_QUERY_PARAMS as readonly string[]).includes(queryKey(part))
}

function parse(url: string) {
  return new URL(url, 'http://local.invalid')
}

export function isSecretUrl(url: string): boolean {
  const { pathname, search } = parse(url)
  return PAY_TOKEN_PATH.test(pathname) || search.slice(1).split('&').some(isSecretParam)
}

/** Адрес для хита: токен в /pay/ заменён, параметры token и uid убраны. Обычный адрес возвращается как есть. */
export function sanitizeHitUrl(url: string): string {
  if (!isSecretUrl(url)) return url
  const parsed = parse(url)
  const query = parsed.search.slice(1).split('&').filter(part => part && !isSecretParam(part)).join('&')
  const path = parsed.pathname.replace(PAY_TOKEN_PATH, PAY_TOKEN_MASK) + (query ? `?${query}` : '') + parsed.hash
  return ABSOLUTE_URL.test(url) ? parsed.origin + path : path
}

/** Запрос страницы без token и uid — для router.replace; null, если убирать нечего. */
export function withoutSecretQuery<T>(query: Record<string, T>): Record<string, T> | null {
  const secret = SECRET_QUERY_PARAMS as readonly string[]
  if (!Object.keys(query).some(key => secret.includes(key))) return null
  return Object.fromEntries(Object.entries(query).filter(([key]) => !secret.includes(key)))
}

/**
 * Убирает со страницы данные гидратации Nuxt (`#__NUXT_DATA__`). В них лежит адрес первого запроса
 * (с токеном оплаты или сброса пароля) и данные страницы — например, токен оплаты в заказе из кабинета.
 * Nuxt читает их один раз при старте и держит в памяти, поэтому к подключению счётчика они уже не нужны,
 * а Вебвизор, записывающий страницу, их не увидит.
 */
export function removeHydrationPayload(doc: { getElementById(id: string): { remove(): void } | null }): void {
  doc.getElementById('__NUXT_DATA__')?.remove()
}

export type HitOptions ={ title: string, referer?: string }
export type GoalParams = Record<string, string | number>

/** Цель «оплата прошла» (JavaScript-событие в Метрике): и при оформлении заказа, и по ссылке /pay/. */
export const PAYMENT_GOAL = 'payment_success'

/** Цель «заказ создан»: сразу при создании, не зависит от способа оплаты и возврата из окна оплаты. */
export const ORDER_GOAL = 'order_created'

/** Параметры целей заказа и оплаты: order_price — доход по цели в отчётах Метрики. */
export function orderGoalParams(orderNumber: string, amount: number): GoalParams {
  return { order_id: orderNumber, order_price: amount, currency: 'RUB' }
}

/**
 * Решает, когда подключать счётчик и какой адрес отправлять в хит.
 * Пока адрес страницы содержит секрет, счётчик не подключается: тег Метрики (Вебвизор, карта кликов)
 * сам читает location, поэтому очистки хита мало. Подключение — на первой странице без секрета.
 * Цель, достигнутая до подключения (оплата на /pay/), ждёт его и уходит сразу после первого хита.
 */
export function createHitTracker(deps: {
  init: () => void
  hit: (url: string, options: HitOptions) => void
  goal?: (name: string, params: GoalParams) => void
}) {
  let initialised = false
  let lastHitUrl = ''
  let previousUrl = ''
  const pendingGoals: [string, GoalParams][] = []

  function flushGoals() {
    for (const [name, params] of pendingGoals.splice(0)) deps.goal?.(name, params)
  }

  return {
    get initialised() {
      return initialised
    },
    reachGoal(name: string, params: GoalParams) {
      pendingGoals.push([name, params])
      if (initialised) flushGoals()
    },
    track(href: string, title: string) {
      const url = sanitizeHitUrl(href)
      if (!initialised) {
        if (isSecretUrl(href)) {
          previousUrl = url
          return
        }
        deps.init()
        initialised = true
      }
      if (url === lastHitUrl) return
      deps.hit(url, previousUrl ? { title, referer: previousUrl } : { title })
      lastHitUrl = url
      previousUrl = url
      flushGoals()
    },
  }
}
