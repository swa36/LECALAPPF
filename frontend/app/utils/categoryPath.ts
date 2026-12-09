export function categorySlugPath(path: string | string[] | undefined): string | undefined {
  const segments = Array.isArray(path) ? path : path?.split('/') ?? []
  // Vue Router может передать конечный слэш отдельным пустым сегментом.
  const slugs = segments.at(-1) === '' ? segments.slice(0, -1) : segments
  if (!slugs.length || slugs.some(slug => !/^[a-z0-9_-]+$/i.test(slug))) return

  return slugs.join('/')
}
