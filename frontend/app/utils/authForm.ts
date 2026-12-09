export function fieldErrors(apiError: unknown): Record<string, string> {
  if (!apiError || typeof apiError !== 'object' || Array.isArray(apiError)) return {}

  const errors = new Map<string, string>()
  for (const [field, value] of Object.entries(apiError)) {
    const message = Array.isArray(value) ? value.find(item => typeof item === 'string' && item.trim()) : value
    if (typeof message !== 'string' || !message.trim()) continue

    if (field === 'detail') {
      if (!errors.has('form')) errors.set('form', message)
    } else {
      errors.set(field === 'non_field_errors' ? 'form' : field, message)
    }
  }
  return Object.fromEntries(errors)
}

export function authReturnPath(next: unknown): string {
  if (typeof next === 'string' && /^\/(?!\/)[^\s\\\u0000-\u001f\u007f]*$/u.test(next)) {
    // После удаления сегментов «.» и «..» путь тоже должен начинаться с одного слэша.
    const { pathname } = new URL(next, 'https://storefront.invalid')
    if (!pathname.startsWith('//')) return next
  }
  return '/account/'
}
