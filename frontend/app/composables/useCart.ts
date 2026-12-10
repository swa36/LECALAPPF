import type { NuxtApp } from '#app'
import type { components } from '~/types/api'
import { clampQuantity } from '~/utils/cart'
import { cartChangeEvent, pushEcommerce, ymProductFromCartItem } from '~/utils/ecommerce'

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

  function reportChange(before: CartView['items'][number] | undefined, snapshot: CartView) {
    const change = cartChangeEvent(before, snapshot.items.find(i => i.id === before?.id))
    if (change) pushEcommerce(change.action, [change.product])
  }

  return {
    cart,
    load,
    loadSession,
    async add(productSlug: string, applicabilityId: number | null = null) {
      const snapshot = await write('POST', 'items/', {
        product: productSlug,
        applicability: applicabilityId,
      } satisfies components['schemas']['AddCartItem'])
      const added = snapshot.items.find(i => i.product_slug === productSlug && i.applicability_id === applicabilityId)
      if (added) pushEcommerce('add', [ymProductFromCartItem(added, 1)])
      return snapshot
    },
    async setQuantity(id: number, q: number) {
      const before = cart.value?.items.find(i => i.id === id)
      const snapshot = await write('PATCH', `items/${id}/`, {
        quantity: clampQuantity(q),
      } satisfies components['schemas']['SetQuantity'])
      reportChange(before, snapshot)
      return snapshot
    },
    async remove(id: number) {
      const before = cart.value?.items.find(i => i.id === id)
      const snapshot = await write('DELETE', `items/${id}/`)
      reportChange(before, snapshot)
      return snapshot
    },
  }
}
