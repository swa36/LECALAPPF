export type YmProduct = { id: string, name: string, price: number, quantity: number, category?: string }
export type YmAction = 'detail' | 'add' | 'remove' | 'purchase'
export type YmActionField = { id: string, revenue?: number }

export function ecommerceEvent(action: YmAction, products: YmProduct[], actionField?: YmActionField) {
  return {
    ecommerce: {
      currencyCode: 'RUB',
      [action]: actionField ? { products, actionField } : { products },
    },
  }
}

// analytics_category — раздел каталога, который сервер уже собрал для Метрики: «Раздел/Подраздел/Марка».
export function ymProductFromDetail(
  detail: { article: string, name: string, price: number | null, analytics_category: string },
): YmProduct {
  return {
    id: detail.article,
    name: detail.name,
    price: detail.price ?? 0,
    quantity: 1,
    category: detail.analytics_category || undefined,
  }
}

type CartLine = { article: string, name: string, unit_price: number, quantity: number, analytics_category: string }

export function ymProductFromCartItem(item: CartLine, quantity = item.quantity): YmProduct {
  return {
    id: item.article,
    name: item.name,
    price: item.unit_price,
    quantity,
    category: item.analytics_category || undefined,
  }
}

/**
 * Товары и сумма заказа для Метрики. Снимать до отправки заказа: гостю сервер создаёт кабинет,
 * смена профиля сбрасывает корзину, и после неё событию покупки брать товары уже неоткуда.
 */
export function orderSnapshot(items: CartLine[], total: number): { products: YmProduct[], total: number } {
  return { products: items.map(item => ymProductFromCartItem(item)), total }
}

/** Событие по фактическому изменению позиции: сравниваются количества до запроса и в ответе сервера. */
export function cartChangeEvent(
  before: CartLine | undefined,
  after: CartLine | undefined,
): { action: 'add' | 'remove', product: YmProduct } | null {
  if (!before) return null
  const delta = (after?.quantity ?? 0) - before.quantity
  if (delta === 0) return null
  return { action: delta > 0 ? 'add' : 'remove', product: ymProductFromCartItem(before, Math.abs(delta)) }
}

/** Без номера счётчика ничего не делает: dataLayer не создаётся. Сбой метрики не выходит наружу. */
export function pushEcommerceTo(target: { dataLayer?: unknown[] }, ymId: string | undefined, event: object) {
  if (!ymId) return
  try {
    target.dataLayer = target.dataLayer || []
    target.dataLayer.push(event)
  }
  catch {
    // Метрика не должна ломать корзину и заказ.
  }
}

export function pushEcommerce(action: YmAction, products: YmProduct[], actionField?: YmActionField) {
  if (!import.meta.client || !products.length) return
  try {
    const ymId = useRuntimeConfig().public.yandexMetrikaId as string
    pushEcommerceTo(window as unknown as { dataLayer?: unknown[] }, ymId, ecommerceEvent(action, products, actionField))
  }
  catch (error) {
    if (import.meta.dev) console.warn('Не удалось отправить событие в Метрику', error)
  }
}
