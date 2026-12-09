const rubles = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
})

export function clampQuantity(n: number): number {
  return Number.isNaN(n) ? 1 : Math.min(99, Math.max(1, Math.trunc(n)))
}

export function formatCartPrice(value: number): string {
  return rubles.format(value)
}

/** Шаг счётчика количества; 0 — убрать товар из корзины. */
export function stepQuantity(current: number, delta: 1 | -1): number {
  const next = current + delta
  return next < 1 ? 0 : clampQuantity(next)
}
