// Все страницы сайта живут по адресам со слешем на конце; адрес без слеша — дубль, его отдаём 301.
const SERVICE_PATH = /^\/(?:api|media|_nuxt)(?:\/|$)|^\/__nuxt/
const FILE_EXTENSION = /\.[a-z\d]+$/i

/** Куда перенаправить страницу без слеша на конце; null — отдавать как есть. */
export function trailingSlashRedirect(path: string, search: string): string | null {
  // «//host» и «/\host» браузер читает как чужой домен: такой адрес не перенаправляем.
  if (!path.startsWith('/') || path.startsWith('//') || path.startsWith('/\\')) return null
  if (path.endsWith('/') || SERVICE_PATH.test(path)) return null
  const lastSegment = path.slice(path.lastIndexOf('/') + 1)
  if (FILE_EXTENSION.test(lastSegment)) return null
  const query = search.startsWith('?') ? search.slice(1) : search
  return `${path}/${query ? `?${query}` : ''}`
}
