import assert from 'node:assert/strict'
import test from 'node:test'
import type { components } from '../app/types/api.d.ts'
import * as subcategories from '../app/utils/subcategories.ts'

const { SUBCATEGORIES_COLLAPSED_LIMIT, needsSubcategoriesToggle, sortSubcategories, subcategoryHidden } = subcategories

type CategorySummary = components['schemas']['CategorySummary']

const child = (name: string): CategorySummary => ({ name, path: `/catalog/${name}/`, count: 1 })

test('Сначала латиница по алфавиту, затем кириллица по алфавиту', () => {
  const sorted = sortSubcategories([child('Лада'), child('peugeot'), child('Audi'), child('Ауди'), child('BMW')])
  assert.deepEqual(sorted.map(item => item.name), ['Audi', 'BMW', 'peugeot', 'Ауди', 'Лада'])
})

test('Цифры и прочие символы идут вместе с латиницей, исходный массив не меняется', () => {
  const input = [child('Москвич'), child('3 серия'), child('Zeekr')]
  const sorted = sortSubcategories(input)
  assert.deepEqual(sorted.map(item => item.name), ['3 серия', 'Zeekr', 'Москвич'])
  assert.deepEqual(input.map(item => item.name), ['Москвич', '3 серия', 'Zeekr'])
})

test('Свёрнутый список прячет всё после первых 20, развёрнутый — ничего', () => {
  assert.equal(SUBCATEGORIES_COLLAPSED_LIMIT, 20)
  assert.equal(subcategoryHidden(19, false), false)
  assert.equal(subcategoryHidden(20, false), true)
  assert.equal(subcategoryHidden(20, true), false)
})

test('Кнопка «Показать ещё» нужна только при больше чем 20 подкатегориях', () => {
  assert.equal(needsSubcategoriesToggle(20), false)
  assert.equal(needsSubcategoriesToggle(21), true)
})
