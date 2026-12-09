import { listQueryFromRoute, routeQueryFor } from './listQuery.ts'

export function searchQueryFromRoute(query: Record<string, unknown>) {
  const rawQuery = Array.isArray(query.q) ? query.q[0] : query.q
  const q = typeof rawQuery === 'string' ? rawQuery.trim() : ''
  const { page } = listQueryFromRoute(query)

  return { q, page }
}

export function searchRouteQuery(q: string, page: number) {
  return { q, ...routeQueryFor({ ordering: 'name', page }) }
}
