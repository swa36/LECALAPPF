const rubles = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
  maximumFractionDigits: 0,
})

export function formatPrice(value: number | null): string {
  return value === null ? 'Цена по запросу' : rubles.format(value)
}
