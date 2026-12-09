import type { NuxtApp } from '#app'
import type { components } from '~/types/api'
import { clampQuantity } from '~/utils/cart'

type CartView = components['schemas']['CartView']
const cartUrl = '/api/v1/cart/'
const requests = new WeakMap<NuxtApp, Promise<CartView>>()

export function useCart() {
  const app = useNuxtApp()
  const cart = useState<CartView | null>('cart', () => null)
  const api = useStorefrontApi()
  const sessionCookie = import.meta.server ? useCookie('sessionid', { readonly: true }) : undefined
  const cacheControl = import.meta.server ? useResponseHeader('Cache-Control') : undefined

  function update(action: () => Promise<CartView>): Promise<CartView> {
    // Снимки применяются по порядку запросов. Первое добавление гостя успевает получить sessionid.
    const previous = requests.get(app) ?? Promise.resolve()
    const next = previous.catch(() => undefined).then(action).then((snapshot) => {
      cart.value = snapshot
      return snapshot
    })
    requests.set(app, next)
    function clear() {
      if (requests.get(app) === next) requests.delete(app)
    }
    void next.then(clear, clear)
    return next
  }

  function load() {
    if (import.meta.server && !sessionCookie?.value) {
      return update(async () => ({ items: [], total: 0, count: 0 }))
    }
    // Корзина входит в данные гидратации страницы вместе со счётчиком.
    if (cacheControl) cacheControl.value = 'private, no-store'
    return update(() => api.get<CartView>(cartUrl))
  }

  function loadSession() {
    return callOnce('cart-session', () => load().catch(() => undefined))
  }

  function write(method: 'POST' | 'PATCH' | 'DELETE', path: string, body?: object) {
    return update(async () => {
      await api.get<void>('/api/v1/account/csrf/')
      return api.request<CartView>(`${cartUrl}${path}`, { method, body })
    })
  }

  return {
    cart,
    load,
    loadSession,
    add(productSlug: string, applicabilityId: number | null = null) {
      return write('POST', 'items/', {
        product: productSlug,
        applicability: applicabilityId,
      } satisfies components['schemas']['AddCartItem'])
    },
    setQuantity(id: number, q: number) {
      return write('PATCH', `items/${id}/`, {
        quantity: clampQuantity(q),
      } satisfies components['schemas']['SetQuantity'])
    },
    remove(id: number) {
      return write('DELETE', `items/${id}/`)
    },
  }
}
