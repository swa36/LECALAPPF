import type { components } from '../../app/types/api.d.ts'
import { pageErrorTitles } from '../../app/utils/apiError.ts'
import { API_RETRY, API_TIMEOUT_MS, retryDroppedConnection } from '../../app/utils/apiPage.ts'
import { buildSitemapXml, requireSiteUrl } from '../utils/sitemap.ts'

export default defineEventHandler(async (event) => {
  const config = useRuntimeConfig(event)
  const siteUrl = requireSiteUrl(config.public.siteUrl, event)
  let xml: string

  try {
    const data = await retryDroppedConnection(() => $fetch<components['schemas']['Sitemap']>('/api/v1/sitemap/', {
      baseURL: config.apiInternalUrl,
      timeout: API_TIMEOUT_MS.server,
      retry: API_RETRY.server,
    }))
    xml = buildSitemapXml(data, siteUrl)
  } catch (cause) {
    throw createError({ statusCode: 503, message: pageErrorTitles[503], cause })
  }

  setResponseHeaders(event, {
    'Content-Type': 'application/xml; charset=utf-8',
    'Cache-Control': 'public, max-age=3600',
  })
  return xml
})
