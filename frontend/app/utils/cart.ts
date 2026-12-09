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
