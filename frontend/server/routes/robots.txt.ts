import { buildRobots } from '../utils/sitemap.ts'

export default defineEventHandler((event) => {
  const { public: { siteUrl } } = useRuntimeConfig(event)

  setResponseHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  return buildRobots(siteUrl || getRequestURL(event).origin)
})
