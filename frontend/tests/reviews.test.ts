import assert from 'node:assert/strict'
import test from 'node:test'
import { reviewParts, scrollEdges } from '../app/utils/reviews.ts'

test('Простой отзыв выводится без подписи', () => {
  assert.deepEqual(reviewParts({ text: 'Супер', pros: '', cons: '' }), [{ label: '', text: 'Супер' }])
})

test('Достоинства и недостатки подписаны, пустые строки пропущены', () => {
  assert.deepEqual(reviewParts({ text: 'Клеил сам', pros: 'Точный крой', cons: '' }), [
    { label: 'Достоинства', text: 'Точный крой' }, { label: 'Комментарий', text: 'Клеил сам' },
  ])
  assert.deepEqual(reviewParts({ text: '', pros: '', cons: 'Нет инструкции' }), [
    { label: 'Недостатки', text: 'Нет инструкции' },
  ])
})

test('Стрелки ленты гаснут на краях и когда листать нечего', () => {
  assert.deepEqual(scrollEdges(0, 900, 2700), { start: true, end: false })
  assert.deepEqual(scrollEdges(900, 900, 2700), { start: false, end: false })
  assert.deepEqual(scrollEdges(1799.4, 900, 2700), { start: false, end: true })
  assert.deepEqual(scrollEdges(0, 900, 900), { start: true, end: true })
})
