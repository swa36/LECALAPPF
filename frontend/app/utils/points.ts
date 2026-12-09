import type { components } from '~/types/api'

type Point = components['schemas']['Point']
export type MapPoint = Point & { lat: number, lon: number }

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
