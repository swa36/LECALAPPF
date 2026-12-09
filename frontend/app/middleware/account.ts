import { useAuth } from '~/composables/useAuth'
import { pageErrorTitles } from '~/utils/apiError'

export default defineNuxtRouteMiddleware(async (to) => {
  if (import.meta.server) {
    useResponseHeader('X-Robots-Tag').value = 'noindex, follow'
    useResponseHeader('Cache-Control').value = 'private, no-store'
  }

  const { me, loadSession, refresh } = useAuth()
  const load = import.meta.server || useNuxtApp().isHydrating ? loadSession : refresh
  try {
    await load()
  } catch {
    throw createError({ statusCode: 503, message: pageErrorTitles[503], fatal: true })
  }

  if (!me.value) {
    return navigateTo({ path: '/login/', query: { next: to.fullPath } }, { redirectCode: 302, replace: true })
  }
})
