import assert from 'node:assert/strict'
import test from 'node:test'
import {
  checkoutEmailCandidate, checkoutErrors, checkoutErrorStep, deliveryEstimateText, idempotencyKeys, phoneDigits, validateCheckout,
  validateDelivery, type CheckoutFields,
} from '../app/utils/checkout.ts'
import { openCloudPaymentsWidget } from '../app/utils/cloudpayments.ts'

const form: CheckoutFields = {
  first_name: 'Иван',
  last_name: 'Иванов',
  email: 'ivan@example.com',
  phone: '8 (900) 572-92-29',
  inn: '402916149469',
  organization: 'ООО Ромашка',
  personal_data_consent: true,
  receipt_consent: true,
  payment_method: 'card',
  delivery: {
    method: 'courier',
    city_guid: '0e9b7384-df9b-433c-8966-9dc4db12c611',
    city: 'Калуга',
    provider: 'cdek',
    address: 'ул. Механизаторов, 40',
  },
}

for (const [field, value] of [
  ['last_name', ' '],
  ['first_name', ''],
  ['email', ''],
  ['email', 'ivan.example.com'],
  ['phone', ''],
  ['phone', '123'],
  ['personal_data_consent', false],
  ['receipt_consent', false],
] as const) {
  test(`оформление: ошибка в поле ${field} (${JSON.stringify(value)})`, () => {
    assert.deepEqual(Object.keys(validateCheckout({ ...form, [field]: value })), [field])
  })
}

for (const inn of ['', '12345678901', 'abcdefghij', '1234567890', '402916149468']) {
  test(`оформление счёта: отклоняет ИНН «${inn}»`, () => {
    const errors = validateCheckout({ ...form, payment_method: 'invoice', inn })
    assert.deepEqual(Object.keys(errors), ['inn'])
  })
}

test('оформление счёта: требует название организации', () => {
  assert.deepEqual(Object.keys(validateCheckout({ ...form, payment_method: 'invoice', organization: ' ' })), ['organization'])
})

for (const [field, value] of [
  ['city_guid', ''],
  ['city', ''],
  ['provider', ''],
  ['address', ' '],
] as const) {
  test(`курьерская доставка: требует ${field}`, () => {
    const delivery = { ...form.delivery, [field]: value }
    assert.deepEqual(Object.keys(validateCheckout({ ...form, delivery })), [`delivery.${field}`])
  })
}

test('доставка в пункт выдачи: требует выбранный пункт', () => {
  const delivery = { ...form.delivery, method: 'point' as const, address: undefined }
  assert.deepEqual(Object.keys(validateCheckout({ ...form, delivery })), ['delivery.point_code'])
  assert.deepEqual(validateCheckout({ ...form, delivery: { ...delivery, point_code: 'PVZ-1' } }), {})
  assert.deepEqual(Object.keys(validateCheckout({ ...form, delivery: { ...delivery, point_address: '' } })), ['delivery.point_address'])
  assert.deepEqual(validateCheckout({ ...form, delivery: { ...delivery, point_address: 'ул. Тестовая, 12' } }), {})
})

test('оформление: принимает заполненную форму с картой и доставкой', () => {
  assert.deepEqual(validateCheckout(form), {})
})

test('оформление: принимает счёт с самовывозом и десятизначным ИНН без согласия на чек', () => {
  assert.deepEqual(validateCheckout({
    ...form, payment_method: 'invoice', inn: '4028001234', receipt_consent: false, delivery: { method: 'pickup' },
  }), {})
})

test('телефон: приводит российский номер к +7 и отклоняет короткий ввод', () => {
  assert.equal(phoneDigits('8 (900) 572-92-29'), '+79005729229')
  assert.equal(phoneDigits('+7 900 572-92-29'), '+79005729229')
  assert.equal(phoneDigits('9005729229'), '+79005729229')
  assert.equal(phoneDigits('123'), '')
  assert.equal(phoneDigits('8 (900) abc-572-92-29'), '')
})

test('ошибки оформления: сохраняет поля получателя и раскрывает вложенные ошибки доставки', () => {
  assert.deepEqual(checkoutErrors({
    email: ['Проверьте e-mail.'],
    delivery: { tariff_id: ['Выберите тариф заново.'], non_field_errors: ['Доставка недоступна.'] },
    detail: 'Проверьте заказ.',
  }), {
    email: 'Проверьте e-mail.',
    'delivery.tariff_id': 'Выберите тариф заново.',
    'delivery.form': 'Доставка недоступна.',
    form: 'Проверьте заказ.',
  })
})

test('ключ заказа один на все попытки, пока заказ не создан: повтор после обрыва связи не создаёт второй заказ', () => {
  let n = 0
  const keys = idempotencyKeys(() => `key-${++n}`)
  assert.equal(keys.current, 'key-1')
  assert.equal(keys.current, 'key-1')
  keys.rotate()
  assert.equal(keys.current, 'key-2')
})

test('доставка — примерная стоимость, оплачивается при получении; у самовывоза без цены', () => {
  assert.equal(deliveryEstimateText('pickup', 350.5), 'Самовывоз')
  assert.equal(deliveryEstimateText('courier', 350.5), '≈ 350,50 ₽, оплачивается при получении')
  assert.equal(deliveryEstimateText('point', 0), '≈ 0,00 ₽, оплачивается при получении')
  assert.equal(deliveryEstimateText('point', null), 'Стоимость уточнит менеджер')
})

test('виджет получает серверную сумму, номер и чек и различает результат оплаты', async (t) => {
  const receipt = { Items: [], taxationSystem: 1, email: 'ivan@example.com', phone: '+79005729229', amounts: { electronic: 123.45 } }
  const data = {
    public_id: 'test-id', description: 'Оплата заказа', amount: 123.45, currency: 'RUB' as const,
    invoice_id: 'LP-000001', account_id: receipt.email, receipt,
  }
  const pay = t.mock.fn(async (_mode: string, _options: unknown) => ({ status: 'success' }))
  class CloudPayments { pay = pay }
  Object.defineProperty(globalThis, 'window', { configurable: true, value: { cp: { CloudPayments } } })
  t.after(() => Reflect.deleteProperty(globalThis, 'window'))

  assert.equal(await openCloudPaymentsWidget(data), 'success')
  assert.deepEqual(pay.mock.calls[0]?.arguments, ['charge', {
    publicId: 'test-id', description: 'Оплата заказа', amount: 123.45, currency: 'RUB',
    invoiceId: 'LP-000001', accountId: receipt.email, email: receipt.email, requireEmail: true,
    data: { CloudPayments: { CustomerReceipt: receipt } },
  }])
  pay.mock.mockImplementationOnce(async () => ({ status: 'fail' }))
  assert.equal(await openCloudPaymentsWidget(data), 'fail')
  pay.mock.mockImplementationOnce(async () => { throw new Error('Виджет закрыт') })
  assert.equal(await openCloudPaymentsWidget(data), 'fail')
})

test('checkoutEmailCandidate checks only complete addresses, case-insensitively', () => {
  assert.equal(checkoutEmailCandidate(' Buyer@Example.com '), 'buyer@example.com')
  assert.equal(checkoutEmailCandidate('buyer@exa'), '')
  assert.equal(checkoutEmailCandidate(''), '')
})

test('оформление: способ получения обязателен', () => {
  assert.deepEqual(Object.keys(validateDelivery(null)), ['delivery.method'])
  assert.deepEqual(validateDelivery({ method: 'pickup' }), {})
})

test('ошибка сервера открывает шаг, где её поле', () => {
  assert.equal(checkoutErrorStep({ phone: 'x', inn: 'y' }), 1)
  assert.equal(checkoutErrorStep({ 'delivery.city_guid': 'x', inn: 'y' }), 2)
  assert.equal(checkoutErrorStep({ inn: 'x' }), 3)
  assert.equal(checkoutErrorStep({ form: 'x' }), 3)
  assert.equal(checkoutErrorStep({}), null)
})
