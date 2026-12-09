import { buildRobots, requireSiteUrl } from '../utils/sitemap.ts'

export default defineEventHandler((event) => {
  const { public: { siteUrl } } = useRuntimeConfig(event)
  const robots = buildRobots(requireSiteUrl(siteUrl, event))

  setResponseHeader(event, 'Content-Type', 'text/plain; charset=utf-8')
  return robots
})
