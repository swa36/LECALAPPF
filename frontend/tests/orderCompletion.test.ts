import assert from 'node:assert/strict'
import test from 'node:test'

import { completeOrder } from '../app/utils/orderCompletion.ts'

function spy(payment: 'success' | 'fail' | null) {
  const calls: string[] = []
  return {
    calls,
    steps: {
      pay: async () => {
        calls.push('окно оплаты')
        await Promise.resolve()
        calls.push('окно закрыто')
        return payment
      },
      // Смена профиля сбрасывает корзину: до закрытия окна оплаты покупатель увидел бы «Корзина пуста».
      refreshProfile: async () => { calls.push('профиль') },
      showResult: async (status: string) => { calls.push(`результат: ${status}`) },
    },
  }
}

test('Оплата картой: профиль обновляется после закрытия окна оплаты, затем результат', async () => {
  for (const [payment, status] of [['success', 'paid'], ['fail', 'fail'], [null, 'fail']] as const) {
    const { calls, steps } = spy(payment)
    await completeOrder('card', steps)
    assert.deepEqual(calls, ['окно оплаты', 'окно закрыто', 'профиль', `результат: ${status}`])
  }
})

test('Оплата по счёту: без окна оплаты', async () => {
  const { calls, steps } = spy('success')
  await completeOrder('invoice', steps)
  assert.deepEqual(calls, ['профиль', 'результат: invoice'])
})

test('Сбой обновления профиля не мешает показать результат', async () => {
  const { calls, steps } = spy('success')
  await completeOrder('card', { ...steps, refreshProfile: async () => { throw new Error('сеть') } })
  assert.equal(calls.at(-1), 'результат: paid')
})
