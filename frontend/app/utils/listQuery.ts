export type ListQuery = {
  zone?: string
  ordering: 'name' | 'price' | '-price'
  page: number
}

export type ListBase = {
  category?: string
  make?: string
  model?: string
  generation?: string
}

function first(value: unknown): unknown {
  return Array.isArray(value) ? value[0] : value
}

export function listQueryFromRoute(query: Record<string, unknown>): ListQuery {
  const rawPage = first(query.page)
  const rawOrdering = first(query.ordering)
  const rawZone = first(query.zone)
  const pageNumber = typeof rawPage === 'string' && /^\d+$/.test(rawPage) ? Number(rawPage) : rawPage
  const page = typeof pageNumber === 'number' && Number.isSafeInteger(pageNumber) && pageNumber >= 1
    ? pageNumber
    : 1
  const ordering = rawOrdering === 'price' || rawOrdering === '-price' ? rawOrdering : 'name'

  if (typeof rawZone === 'string' && /^[a-z0-9-]+$/.test(rawZone)) {
    return { ordering, page, zone: rawZone }
  }
  return { ordering, page }
}

export function listApiParams(base: ListBase, q: ListQuery): Record<string, string> {
  const filters = Object.fromEntries(Object.entries(base).filter(([, value]) => value !== undefined))
  return { ...filters, ...routeQueryFor(q) }
}

export function routeQueryFor(q: ListQuery): Record<string, string> {
  return {
    ...(q.zone && { zone: q.zone }),
    ...(q.ordering !== 'name' && { ordering: q.ordering }),
    ...(q.page !== 1 && { page: String(q.page) }),
  }
}

export function listResetQuery<T>(statusCode: number | undefined, query: Record<string, T>) {
  if (statusCode !== 404 || (!Object.hasOwn(query, 'zone') && listQueryFromRoute(query).page === 1)) return

  const { zone, page, ...remaining } = query
  return remaining
}

export function listPageQuery(query: ListQuery, page: number): Record<string, string> {
  return routeQueryFor({ ...query, page })
}
