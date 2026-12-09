const rubles = new Intl.NumberFormat('ru-RU', {
  style: 'currency',
  currency: 'RUB',
  maximumFractionDigits: 0,
})

export function formatPrice(value: number | null): string {
  return value === null ? 'Цена по запросу' : rubles.format(value)
}

export function formatProductionTime(value: string): string {
  const time = value.trim()
  if (!time) return 'Под заказ'
  return /заказ/i.test(time) ? time : `Под заказ · ${time}`
}

const integers = new Intl.NumberFormat('ru-RU')
const pluralRules = new Intl.PluralRules('ru-RU')

export function formatCount(count: number, forms: { one: string; few: string; many: string }): string {
  const plural = pluralRules.select(count)
  const form = plural === 'one' || plural === 'few' ? forms[plural] : forms.many
  return integers.format(count) + '\u00a0' + form
}
