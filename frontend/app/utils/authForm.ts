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

const SOCIAL_ERRORS: Record<string, string> = {
  denied: 'Вы отменили вход через сервис. Войдите по паролю или попробуйте ещё раз.',
  failed: 'Не удалось войти через сервис. Попробуйте ещё раз или войдите по паролю.',
  forbidden: 'Для этого кабинета вход через сервис закрыт. Войдите по e-mail и паролю.',
  busy: 'Слишком много попыток входа. Подождите минуту и попробуйте ещё раз.',
}

/** Сообщение по коду social_error, с которым сервер вернул покупателя на страницу входа. */
export function socialLoginError(code: unknown): string {
  return typeof code === 'string' && Object.hasOwn(SOCIAL_ERRORS, code) ? SOCIAL_ERRORS[code]! : ''
}
