import assert from 'node:assert/strict'
import test from 'node:test'
import { inquiryKindForSlug, validateInquiry } from '../app/utils/inquiry.ts'

test('форма заявки: страница «Оптовикам» и «Контакты», остальные без формы', () => {
  assert.equal(inquiryKindForSlug('wholesale'), 'wholesale')
  assert.equal(inquiryKindForSlug('contact'), 'feedback')
  assert.equal(inquiryKindForSlug('delivery'), null)
})

const form = { name: 'Иван', phone: '+7 900 123-45-67', email: '', message: 'Нужен прайс', personal_data_consent: true }

test('заявка: нужен телефон или e-mail, имя, сообщение и согласие', () => {
  assert.deepEqual(validateInquiry(form), {})
  assert.deepEqual(validateInquiry({ ...form, phone: '', email: 'ivan@example.com' }), {})
  assert.deepEqual(Object.keys(validateInquiry({ ...form, phone: ' ', email: '' })), ['phone'])
  assert.deepEqual(Object.keys(validateInquiry({ ...form, email: 'ivan.example.com' })), ['email'])
  assert.deepEqual(Object.keys(validateInquiry({ ...form, name: ' ' })), ['name'])
  assert.deepEqual(Object.keys(validateInquiry({ ...form, message: '' })), ['message'])
  assert.deepEqual(Object.keys(validateInquiry({ ...form, personal_data_consent: false })), ['personal_data_consent'])
})

test('validateInquiry treats a bare country code as no phone and rejects incomplete numbers', () => {
  assert.deepEqual(validateInquiry({ ...form, phone: '+7', email: 'ivan@example.com' }), {})
  assert.deepEqual(Object.keys(validateInquiry({ ...form, phone: '+375', email: '' })), ['phone'])
  assert.deepEqual(Object.keys(validateInquiry({ ...form, phone: '+7 (900) 12', email: 'ivan@example.com' })), ['phone'])
  assert.deepEqual(validateInquiry({ ...form, phone: '+375 (29) 123-45-67' }), {})
})
