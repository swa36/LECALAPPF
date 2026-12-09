import assert from 'node:assert/strict'
import test from 'node:test'
import * as carousel from '../app/utils/imageCarousel.ts'

const { hoverImageIndex, stepImageIndex, swipeImageIndex } = carousel

test('Наведение делит фото на равные полосы по ширине', () => {
  assert.equal(hoverImageIndex(0, 300, 3), 0)
  assert.equal(hoverImageIndex(99, 300, 3), 0)
  assert.equal(hoverImageIndex(100, 300, 3), 1)
  assert.equal(hoverImageIndex(299, 300, 3), 2)
})

test('Наведение за краями и без фото не выходит за список', () => {
  assert.equal(hoverImageIndex(-5, 300, 3), 0)
  assert.equal(hoverImageIndex(300, 300, 3), 2)
  assert.equal(hoverImageIndex(50, 0, 3), 0)
  assert.equal(hoverImageIndex(50, 300, 0), 0)
})

test('Свайп влево листает вперёд, вправо — назад, короткий не листает', () => {
  assert.equal(swipeImageIndex(0, 40, 3), 1)
  assert.equal(swipeImageIndex(1, -40, 3), 0)
  assert.equal(swipeImageIndex(1, 20, 3), 1)
  assert.equal(swipeImageIndex(2, 40, 3), 2)
  assert.equal(swipeImageIndex(0, -40, 3), 0)
})

test('Стрелки останавливаются на краях', () => {
  assert.equal(stepImageIndex(0, 1, 3), 1)
  assert.equal(stepImageIndex(2, 1, 3), 2)
  assert.equal(stepImageIndex(0, -1, 3), 0)
})
