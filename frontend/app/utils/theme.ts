export type ThemePref = 'light' | 'dark' | 'system'
export type ThemeName = 'light' | 'dark'

export const THEME_COOKIE = 'lekala_theme'
export const THEME_RESOLVED_COOKIE = 'lekala_theme_resolved'

export function parseThemePref(value: unknown): ThemePref {
  return value === 'light' || value === 'dark' ? value : 'system'
}

export function resolveTheme(
  pref: ThemePref,
  { resolvedCookie, hint }: { resolvedCookie?: string; hint?: string | null },
): ThemeName {
  if (pref !== 'system') return pref
  if (resolvedCookie === 'light' || resolvedCookie === 'dark') return resolvedCookie
  return hint === 'dark' ? 'dark' : 'light'
}
