import { apiResponseStatus } from '~/utils/apiError'
import { loadCloudPaymentsWidget, openCloudPaymentsWidget, type PaymentData, type WidgetResult } from '~/utils/cloudpayments'

/** Оплата уже созданного заказа: сервер отдаёт сумму и чек, виджет CloudPayments принимает карту. */
export function useOrderPayment() {
  const api = useStorefrontApi()
  const pending = ref(false)
  const error = ref('')

  function preload() {
    if (!import.meta.client) return
    void loadCloudPaymentsWidget().catch(() => undefined)
  }

  async function pay(paymentDataUrl: string): Promise<WidgetResult | null> {
    if (pending.value) return null
    pending.value = true
    error.value = ''
    try {
      const [data] = await Promise.all([api.get<PaymentData>(paymentDataUrl), loadCloudPaymentsWidget()])
      const result = await openCloudPaymentsWidget(data)
      if (result === 'fail') error.value = 'Оплата не прошла. Попробуйте ещё раз или выберите другую карту.'
      return result
    } catch (err) {
      const detail = (err as { data?: { detail?: unknown } } | null)?.data?.detail
      const status = apiResponseStatus(err)
      error.value = (status === 409 || status === 503) && typeof detail === 'string'
        ? detail
        : 'Не удалось открыть оплату. Попробуйте ещё раз.'
      return null
    } finally {
      pending.value = false
    }
  }

  return { pending, error, pay, preload }
}

/**
 * Токен оплаты для страницы «Заказ оформлен» передаётся в состоянии приложения, а не в адресе:
 * адрес видят Метрика и история браузера. После перезагрузки страницы кнопки оплаты и счёта пропадают —
 * ссылка на оплату есть в письме о заказе.
 */
export function useCheckoutPaymentToken() {
  return useState<string>('checkout-payment-token', () => '')
}

/** E-mail для страницы входа, когда гость с зарегистрированным адресом идёт войти (в адрес страницы не кладём). */
export function useLoginEmail() {
  return useState<string>('login-email', () => '')
}

/** Гостю при заказе создан личный кабинет и выполнен вход — показать это на странице «Заказ оформлен». */
export function useCheckoutAccountCreated() {
  return useState<boolean>('checkout-account-created', () => false)
}

/** Прежние цены позиций, когда при оформлении сервер сообщил, что цены изменились: id позиции → цена за штуку. */
export function useCartOldPrices() {
  return useState<Record<number, number>>('cart-old-prices', () => ({}))
}
