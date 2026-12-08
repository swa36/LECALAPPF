import { createThemePreference } from '~/composables/useTheme'

const colorSchemeHint = 'Sec-CH-Prefers-Color-Scheme'

export default defineNuxtPlugin({
  name: 'lekala-theme',
  dependsOn: ['vuetify'],
  setup(nuxtApp) {
    let hint: string | null | undefined
    if (import.meta.server) {
      hint = useRequestHeader('sec-ch-prefers-color-scheme')
      useResponseHeader('Accept-CH').value = colorSchemeHint
      useResponseHeader('Critical-CH').value = colorSchemeHint
      const vary = useResponseHeader('Vary')
      vary.value = [vary.value, 'Cookie', colorSchemeHint].flat().filter(Boolean).join(', ')
    }

    const { controls, media, syncSystemTheme } = createThemePreference(hint)
    const vuetifyTheme = nuxtApp.$vuetify.theme
    watch(controls.theme, name => vuetifyTheme.change(name), { immediate: true })

    if (media) {
      nuxtApp.hooks.hookOnce('app:suspense:resolve', () => {
        syncSystemTheme()
        media.addEventListener('change', syncSystemTheme)
      })
      onScopeDispose(() => media.removeEventListener('change', syncSystemTheme))
    }

    return { provide: { lekalaTheme: controls } }
  },
})
