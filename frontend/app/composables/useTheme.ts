import {
  parseThemePref,
  resolveTheme,
  THEME_COOKIE,
  THEME_RESOLVED_COOKIE,
  type ThemeName,
  type ThemePref,
} from '~/utils/theme'

const cookieOptions = { maxAge: 60 * 60 * 24 * 365, sameSite: 'lax' } as const

export function createThemePreference(hint?: string | null) {
  const prefCookie = useCookie<string>(THEME_COOKIE, cookieOptions)
  const resolvedCookie = useCookie<string>(THEME_RESOLVED_COOKIE, cookieOptions)
  const pref = useState<ThemePref>('lekala-theme-pref', () => parseThemePref(prefCookie.value))
  // Nuxt передаёт серверное решение клиенту для первого рендера при гидратации.
  const resolved = useState<ThemeName>('lekala-theme-name', () =>
    resolveTheme(pref.value, { resolvedCookie: resolvedCookie.value, hint }),
  )
  const theme = computed(() => resolved.value)
  const media = import.meta.client ? window.matchMedia('(prefers-color-scheme: dark)') : undefined

  function applyTheme(value: ThemeName) {
    resolved.value = value
    resolvedCookie.value = value
  }

  function setPref(value: ThemePref) {
    pref.value = value
    prefCookie.value = value
    const systemTheme = media ? (media.matches ? 'dark' : 'light') : resolvedCookie.value
    applyTheme(resolveTheme(value, { resolvedCookie: systemTheme, hint }))
  }

  function syncSystemTheme() {
    if (pref.value === 'system' && media) {
      applyTheme(media.matches ? 'dark' : 'light')
    }
  }

  return { controls: { pref, theme, setPref }, media, syncSystemTheme }
}

export function useTheme() {
  return useNuxtApp().$lekalaTheme
}
