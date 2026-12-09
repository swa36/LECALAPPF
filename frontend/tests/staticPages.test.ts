import assert from 'node:assert/strict'
import { test } from 'node:test'
import { isTopLevelPage, staticPagePath } from '../app/utils/staticPages.ts'

test('только информационные страницы из списка получают адрес верхнего уровня', () => {
  for (const slug of ['delivery', 'payment', 'about', 'contact', 'wholesale', 'rules', 'policy']) {
    assert.equal(isTopLevelPage(slug), true, slug)
  }
  assert.equal(isTopLevelPage('cars'), false)
  assert.equal(isTopLevelPage('no-such-page'), false)
})

test('адрес информационной страницы зависит от её slug', () => {
  assert.equal(staticPagePath('payment'), '/payment/')
  assert.equal(staticPagePath('other'), '/info/other/')
})
