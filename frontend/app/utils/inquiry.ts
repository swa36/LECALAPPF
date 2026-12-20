import { normalizePhone, PHONE_ERROR } from './phone.ts'

export type InquiryKind = 'wholesale' | 'feedback'

const KIND_BY_SLUG: Record<string, InquiryKind> = { wholesale: 'wholesale', contact: 'feedback' }
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

/** Под текстом каких страниц стоит форма заявки. */
export function inquiryKindForSlug(slug: string): InquiryKind | null {
  return KIND_BY_SLUG[slug] ?? null
}

export type InquiryFields = { name: string, phone: string, email: string, message: string, personal_data_consent: boolean }

/** Телефон заявки: один код страны из маски («+7», «+375») считается пустым полем. */
export function inquiryPhone(value: string): string {
  const phone = value.trim()
  return /^\+\d{0,3}$/.test(phone) ? '' : phone
}

export function validateInquiry(form: InquiryFields): Record<string, string> {
  const errors: Record<string, string> = {}
  if (!form.name.trim()) errors.name = 'Укажите имя.'
  const email = form.email.trim()
  const phone = inquiryPhone(form.phone)
  if (!phone && !email) errors.phone = 'Укажите телефон или e-mail.'
  else if (phone && !normalizePhone(phone)) errors.phone = PHONE_ERROR
  else if (email && !EMAIL.test(email)) errors.email = 'Проверьте e-mail.'
  if (!form.message.trim()) errors.message = 'Напишите сообщение.'
  if (!form.personal_data_consent) errors.personal_data_consent = 'Подтвердите согласие на обработку персональных данных.'
  return errors
}
