import type { components } from '~/types/api'
import { formatCartPrice } from './cart.ts'
import { checkInn } from './inn.ts'
import { normalizePhone, PHONE_ERROR } from './phone.ts'

type DeliveryMethod = components['schemas']['MethodEnum']
type PaymentMethod = components['schemas']['PaymentMethodEnum']

export type DeliveryCountry = components['schemas']['CountryEnum']

export const DELIVERY_COUNTRIES: { code: DeliveryCountry, name: string }[] = [
  { code: 'RU', name: 'Россия' },
  { code: 'KZ', name: 'Казахстан' },
  { code: 'BY', name: 'Беларусь' },
]

export type CheckoutDelivery = {
  method: DeliveryMethod
  /** Страна доставки; без неё — Россия. */
  country?: DeliveryCountry
  city_guid?: string
  city?: string
  /** Ключ ТК из админки. */
  provider?: string
  /** Тариф примерной стоимости; без него заказ сохранится без цены доставки. */
  tariff_id?: number
  address?: string
  point_code?: string
  point_address?: string
}

export type CheckoutFields = {
  first_name: string
  last_name: string
  email: string
  phone: string
  inn: string
  organization: string
  personal_data_consent: boolean
  receipt_consent: boolean
  payment_method: PaymentMethod
  delivery: CheckoutDelivery
}

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export type CheckoutEmailStatus = 'idle' | 'checking' | 'available' | 'registered' | 'error'

export const REGISTERED_EMAIL_MESSAGE =
  'Этот адрес электронной почты уже зарегистрирован. Пожалуйста, войдите в личный кабинет для оформления заказа.'

/** E-mail гостя для проверки «уже зарегистрирован»: '' — пока не похож на адрес. */
export function checkoutEmailCandidate(value: string): string {
  const email = value.trim().toLowerCase()
  return EMAIL.test(email) ? email : ''
}

function blank(value: string | undefined) {
  return !value?.trim()
}

/** Номер России, Казахстана или Беларуси для сервера или '' для неполного ввода. */
export const phoneDigits = normalizePhone

export type CheckoutStep = 1 | 2 | 3

/** Шаг 1 — контакты. */
export function validateContacts(form: Pick<CheckoutFields, 'first_name' | 'last_name' | 'email' | 'phone'>): Record<string, string> {
  const errors: Record<string, string> = {}
  if (blank(form.email)) errors.email = 'Укажите e-mail.'
  else if (!EMAIL.test(form.email.trim())) errors.email = 'Проверьте e-mail.'
  if (!phoneDigits(form.phone)) errors.phone = PHONE_ERROR
  if (blank(form.first_name)) errors.first_name = 'Укажите имя.'
  if (blank(form.last_name)) errors.last_name = 'Укажите фамилию.'
  return errors
}

/** Шаг 2 — получение. Ключи — `delivery.<поле>`. */
export function validateDelivery(delivery: CheckoutDelivery | null): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!delivery) {
    errors['delivery.method'] = 'Выберите способ получения.'
    return errors
  }
  if (delivery.method === 'pickup') return errors
  if (blank(delivery.city_guid)) errors['delivery.city_guid'] = 'Выберите город из подсказок.'
  if (blank(delivery.city)) errors['delivery.city'] = 'Укажите город.'
  if (blank(delivery.provider)) errors['delivery.provider'] = 'Выберите способ получения.'
  if (delivery.method === 'courier' && blank(delivery.address)) errors['delivery.address'] = 'Укажите адрес доставки.'
  if (delivery.method === 'point' && blank(delivery.point_code) && blank(delivery.point_address)) {
    if (delivery.point_address === undefined) errors['delivery.point_code'] = 'Выберите пункт выдачи.'
    else errors['delivery.point_address'] = 'Укажите адрес пункта выдачи.'
  }
  return errors
}

/** Шаг 3 — оплата: реквизиты для счёта и согласия. */
export function validatePayment(
  form: Pick<CheckoutFields, 'inn' | 'organization' | 'payment_method' | 'personal_data_consent' | 'receipt_consent'>,
): Record<string, string> {
  const errors: Record<string, string> = {}
  if (form.payment_method === 'invoice') {
    const inn = checkInn(form.inn)
    if (!inn.ok) errors.inn = inn.error
    if (blank(form.organization)) errors.organization = 'Укажите название организации.'
  }
  if (!form.personal_data_consent) errors.personal_data_consent = 'Подтвердите согласие на обработку персональных данных.'
  if (form.payment_method === 'card' && !form.receipt_consent) {
    errors.receipt_consent = 'Подтвердите согласие на получение чека.'
  }
  return errors
}

/** Ошибки формы оформления: ключ — поле (у доставки `delivery.<поле>`), значение — текст. */
export function validateCheckout(form: CheckoutFields): Record<string, string> {
  return { ...validateContacts(form), ...validateDelivery(form.delivery), ...validatePayment(form) }
}

const CONTACT_FIELDS = new Set(['first_name', 'last_name', 'email', 'phone'])

/** Шаг, который надо открыть, чтобы покупатель увидел ошибку поля. */
export function checkoutErrorStep(errors: Record<string, string>): CheckoutStep | null {
  const keys = Object.keys(errors)
  if (keys.some(key => CONTACT_FIELDS.has(key))) return 1
  if (keys.some(key => key.startsWith('delivery.'))) return 2
  return keys.length ? 3 : null
}

function firstMessage(value: unknown): string | undefined {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(firstMessage).find(Boolean)
  return undefined
}

/** Ошибки ответа API (400) → те же ключи, что у validateCheckout; общие — под `form`. */
export function checkoutErrors(data: unknown): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!data || typeof data !== 'object') return errors
  for (const [field, value] of Object.entries(data as Record<string, unknown>)) {
    if (field === 'detail' || field === 'non_field_errors') {
      const message = firstMessage(value)
      if (message) errors.form = message
    } else if (field === 'delivery' && value && typeof value === 'object' && !Array.isArray(value)) {
      for (const [inner, innerValue] of Object.entries(value as Record<string, unknown>)) {
        const message = firstMessage(innerValue)
        if (message) errors[inner === 'non_field_errors' ? 'delivery.form' : `delivery.${inner}`] = message
      }
    } else {
      const message = firstMessage(value)
      if (message) errors[field] = message
    }
  }
  return errors
}

/**
 * Доставка в итогах: оплачиваются только товары, доставку покупатель платит перевозчику
 * при получении — на сайте показываем примерную стоимость.
 */
export function deliveryEstimateText(method: DeliveryMethod, price: number | null): string {
  if (method === 'pickup') return 'Самовывоз'
  return price === null ? 'Стоимость уточнит менеджер' : `≈ ${formatCartPrice(price)}, оплачивается при получении`
}

/**
 * Ключ идемпотентности заказа: один на все попытки, пока заказ не создан. Если ответ сервера потерялся
 * (таймаут), повторное нажатие получает уже созданный заказ, а не «корзина пуста». Новый ключ — после успеха.
 */
export function idempotencyKeys(make: () => string = () => crypto.randomUUID()) {
  let key = make()
  return {
    get current() { return key },
    rotate() { key = make() },
  }
}
