import type { components } from '~/types/api'
import { apiResponseStatus } from '~/utils/apiError'
import { fieldErrors } from '~/utils/authForm'

type Account = components['schemas']
type Me = Account['Me']
const accountUrl = '/api/v1/account/'

export function useAuth() {
  const me = useState<Me | null>('me', () => null)
  const api = useStorefrontApi()
  const sessionCookie = import.meta.server ? useCookie('sessionid', { readonly: true }) : undefined
  const cacheControl = import.meta.server ? useResponseHeader('Cache-Control') : undefined

  async function refresh() {
    if (import.meta.server && !sessionCookie?.value) {
      me.value = null
      return me.value
    }

    try {
      me.value = await api.get<Me>(`${accountUrl}me/`)
      // Nuxt включает профиль в данные для гидратации.
      if (cacheControl) cacheControl.value = 'private, no-store'
    } catch (error) {
      if (apiResponseStatus(error) !== 401) throw error
      me.value = null
    }
    return me.value
  }

  function loadSession() {
    return callOnce('account-session', refresh)
  }

  async function write<T>(path: string, body?: object, method: 'POST' | 'PATCH' = 'POST') {
    // Django обновляет CSRF-cookie при входе и регистрации.
    await api.get<void>(`${accountUrl}csrf/`)
    return api.request<T>(`${accountUrl}${path}`, { method, body })
  }

  return {
    me,
    refresh,
    loadSession,
    async login(email: string, password: string) {
      me.value = await write<Me>('login/', { email, password } satisfies Account['Login'])
    },
    /** Незавершённый вход через внешний сервис; 404 — его нет или время вышло. */
    socialPending() {
      return api.get<Account['SocialPending']>(`${accountUrl}oauth/pending/`)
    },
    socialEmail(email: string) {
      return write<Account['SocialPending']>('oauth/email/', { email } satisfies Account['SocialEmail'])
    },
    async socialComplete(data: Account['SocialComplete']) {
      me.value = await write<Me>('oauth/complete/', data)
    },
    async socialLink(password: string) {
      me.value = await write<Me>('oauth/link/', { password } satisfies Account['SocialLink'])
    },
    async logout() {
      await write<void>('logout/')
      me.value = null
    },
    async register(data: Account['Register']) {
      me.value = await write<Me>('register/', data)
    },
    async updateProfile(data: Account['PatchedProfile']) {
      me.value = await write<Me>('me/', data, 'PATCH')
    },
    changePassword(data: Account['PasswordChange']) {
      return write<void>('password/change/', data)
    },
    requestPasswordReset(email: string, next?: string) {
      return write<void>('password/reset/', { email, ...(next ? { next } : {}) } satisfies Account['PasswordReset'])
    },
    async confirmPasswordReset(data: Account['PasswordResetConfirm']) {
      // После смены пароля сервер сразу выполняет вход.
      await write<void>('password/reset/confirm/', data)
      return refresh()
    },
  }
}

export function useAccountForm(fallbackError: string) {
  const errors = ref<Record<string, string>>({})
  const pending = ref(false)

  async function submit(action: () => Promise<void>, validation: Record<string, string> = {}) {
    if (pending.value) return
    errors.value = validation
    if (Object.keys(validation).length) return

    pending.value = true
    try {
      await action()
    } catch (error) {
      const { data } = (error ?? {}) as { data?: unknown }
      const messages = fieldErrors(data)
      errors.value = Object.keys(messages).length ? messages : { form: fallbackError }
    } finally {
      pending.value = false
    }
  }

  return { errors, pending, submit }
}
