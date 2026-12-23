import type { WidgetResult } from './cloudpayments'

export type OrderResult = 'paid' | 'fail' | 'invoice'

/**
 * Что происходит после создания заказа. Профиль перечитывается только после окна оплаты: гостю сервер
 * создаёт кабинет, смена профиля сбрасывает корзину, и вместо оформления покупатель видел за окном оплаты
 * «Корзина пуста».
 */
export async function completeOrder(paymentMethod: string, steps: {
  pay: () => Promise<WidgetResult | null>
  refreshProfile: () => Promise<unknown>
  showResult: (status: OrderResult) => Promise<unknown>
}): Promise<void> {
  let status: OrderResult = 'invoice'
  if (paymentMethod === 'card') status = await steps.pay() === 'success' ? 'paid' : 'fail'
  await steps.refreshProfile().catch(() => null)
  await steps.showResult(status)
}
