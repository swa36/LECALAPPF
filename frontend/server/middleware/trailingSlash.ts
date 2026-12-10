import { trailingSlashRedirect } from '../utils/trailingSlash.ts'

// /cart и /cart/ — одна страница: поисковикам отдаём 301 на адрес со слешем, как в каноническом URL.
export default defineEventHandler((event) => {
  const method = event.node.req.method
  if (method !== 'GET' && method !== 'HEAD') return
  const url = event.node.req.url || '/'
  const queryStart = url.indexOf('?')
  const path = queryStart === -1 ? url : url.slice(0, queryStart)
  const search = queryStart === -1 ? '' : url.slice(queryStart)
  const location = trailingSlashRedirect(path, search)
  if (location) return sendRedirect(event, location, 301)
})
