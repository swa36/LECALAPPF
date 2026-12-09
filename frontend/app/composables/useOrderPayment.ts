import { apiResponseStatus } from '~/utils/apiError'
import { loadCloudPaymentsWidget, openCloudPaymentsWidget, type PaymentData, type WidgetResult } from '~/utils/cloudpayments'

/** Оплата уже созданного заказа: сервер отдаёт сумму и чек, виджет CloudPayments принимает карту. */
export function useOrderPayment() {
  const api = useStorefrontApi()
  const pending = ref(false)
  const error = ref('')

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

  return { pending, error, pay }
}
