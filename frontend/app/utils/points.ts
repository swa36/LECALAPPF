import type { components } from '~/types/api'
import { formatCartPrice } from './cart.ts'

type Point = components['schemas']['Point']
type Carrier = components['schemas']['Carrier']
type Tariff = components['schemas']['Tariff']
export type MapPoint = Point & { lat: number, lon: number }
/** Координаты в порядке Яндекс Карт: широта, долгота. */
export type LatLon = [number, number]
export type DeliveryMode = 'point' | 'courier'

/** ТК, выбранная по умолчанию. */
export const DEFAULT_CARRIER = 'cdek'

// Пункты одного города лежат в паре градусов друг от друга.
const CITY_SPAN_DEGREES = 2

function median(values: number[]) {
  const sorted = [...values].sort((a, b) => a - b)
  const middle = Math.floor(sorted.length / 2)
  return sorted.length % 2 ? sorted[middle]! : (sorted[middle - 1]! + sorted[middle]!) / 2
}

/** Пункты для карты: с координатами и без явных ошибок в данных служб (точка на другом конце света). */
export function mappablePoints(points: Point[]): MapPoint[] {
  const located = points.filter((point): point is MapPoint => point.lat !== null && point.lon !== null)
  if (!located.length) return []
  const lat = median(located.map(point => point.lat))
  const lon = median(located.map(point => point.lon))
  return located.filter(point => Math.abs(point.lat - lat) <= CITY_SPAN_DEGREES && Math.abs(point.lon - lon) <= CITY_SPAN_DEGREES)
}

/** ТК, которые возят выбранным способом, в порядке из админки. */
export function carriersFor(carriers: Carrier[], mode: DeliveryMode): Carrier[] {
  return carriers.filter(carrier => mode === 'point' ? carrier.point : carrier.door)
}

/** Оставляет текущую ТК, если она возит этим способом; иначе СДЭК, иначе первая из админки. */
export function pickCarrier(carriers: Carrier[], current?: string): string | undefined {
  const keys = carriers.map(carrier => carrier.key)
  if (current && keys.includes(current)) return current
  return keys.includes(DEFAULT_CARRIER) ? DEFAULT_CARRIER : keys[0]
}

/** Самый дешёвый тариф каждой ТК (при равной цене — с меньшим сроком). */
export function cheapestTariffs(tariffs: Tariff[]): Record<string, Tariff> {
  const result: Record<string, Tariff> = {}
  for (const tariff of tariffs) {
    const best = result[tariff.provider]
    const faster = (tariff.days_max ?? Infinity) < (best?.days_max ?? Infinity)
    if (!best || tariff.price < best.price || (tariff.price === best.price && faster)) result[tariff.provider] = tariff
  }
  return result
}

export function deliveryDays(tariff: Pick<Tariff, 'days_min' | 'days_max'>): string {
  const { days_min: min, days_max: max } = tariff
  if (min === null && max === null) return ''
  if (min === null || max === null || min === max) return `${max ?? min} дн.`
  return `${min}–${max} дн.`
}

/** Подпись под ТК: примерная цена и срок или что стоимость уточнит менеджер. */
export function tariffLabel(tariff: Tariff | undefined): string {
  if (!tariff) return 'Стоимость уточнит менеджер'
  return [`≈ ${formatCartPrice(tariff.price)}`, deliveryDays(tariff)].filter(Boolean).join(' · ')
}

/** Адрес курьеру: улица и дом из подсказки плюс квартира или офис. Голый номер считаем квартирой. */
export function courierAddress(address: string, flat: string): string {
  const street = address.trim()
  const room = flat.trim()
  if (!street || !room) return street
  return `${street}, ${/^\d+[а-яa-z]?$/i.test(room) ? `кв. ${room}` : room}`
}

/** «1 пункт», «3 пункта», «12 пунктов». */
export function pointsCount(count: number): string {
  const tens = count % 100
  const units = count % 10
  const word = tens >= 11 && tens <= 14 ? 'пунктов' : units === 1 ? 'пункт' : units >= 2 && units <= 4 ? 'пункта' : 'пунктов'
  return `${count} ${word}`
}
