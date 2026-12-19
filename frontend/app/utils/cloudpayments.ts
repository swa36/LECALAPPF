import type { components } from '~/types/api'

export type PaymentData = components['schemas']['PaymentData']
export type WidgetResult = 'success' | 'fail'

const WIDGET_SRC = 'https://widget.cloudpayments.ru/bundles/cloudpayments.js'

type CloudPaymentsWidget = { pay: (mode: string, options: unknown) => Promise<{ status?: string }> }
type CloudPaymentsWindow = { cp?: { CloudPayments: new () => CloudPaymentsWidget } }

function widgetWindow() {
  return (globalThis as { window?: CloudPaymentsWindow }).window
}

let loading: Promise<void> | undefined

/** Скрипт виджета грузится только при оплате, а не на каждой странице. */
export function loadCloudPaymentsWidget(): Promise<void> {
  if (widgetWindow()?.cp) return Promise.resolve()
  loading ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement('script')
    script.src = WIDGET_SRC
    script.async = true
    script.onload = () => resolve()
    script.onerror = () => {
      loading = undefined
      script.remove()
      reject(new Error('Не удалось загрузить виджет оплаты'))
    }
    document.head.append(script)
  })
  return loading
}

/** Открывает виджет с суммой, номером и чеком, которые сформировал сервер. */
export async function openCloudPaymentsWidget(data: PaymentData): Promise<WidgetResult> {
  const cp = widgetWindow()?.cp
  if (!cp) return 'fail'
  try {
    const result = await new cp.CloudPayments().pay('charge', {
      publicId: data.public_id,
      description: data.description,
      amount: data.amount,
      currency: data.currency,
      invoiceId: data.invoice_id,
      accountId: data.account_id,
      // Почта из заказа: покупатель уже ввёл её при оформлении, виджет не просит её второй раз.
      email: data.receipt.email,
      requireEmail: true,
      data: { CloudPayments: { CustomerReceipt: data.receipt } },
    })
    return result?.status === 'success' ? 'success' : 'fail'
  } catch {
    return 'fail'
  }
}
