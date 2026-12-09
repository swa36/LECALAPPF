import type { components } from '~/types/api'

type Status = components['schemas']['StatusEnum']
type PaymentMethod = components['schemas']['PaymentMethodEnum']

export function orderStatusLabel(status: Status, paymentMethod: PaymentMethod): string {
  if (status === 'paid') return 'Оплачен'
  if (status === 'canceled') return 'Отменён'
  return paymentMethod === 'invoice' ? 'Ожидает оплаты по счёту' : 'Ожидает оплаты'
}

export function paymentMethodLabel(paymentMethod: PaymentMethod): string {
  return paymentMethod === 'invoice' ? 'По счёту' : 'Картой онлайн'
}

export function canPayByCard(order: { status: Status, payment_method: PaymentMethod }): boolean {
  return order.status === 'new' && order.payment_method === 'card'
}
