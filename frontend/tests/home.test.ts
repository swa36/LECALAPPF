import assert from 'node:assert/strict'
import test from 'node:test'
import * as home from '../app/utils/home.ts'

const { firstParagraphText } = home

test('Для второй страницы новинок запрашивает 12 товаров от новых к старым', () => {
  assert.deepEqual(home.newProductsQuery(2), { ordering: 'new', with_price: 1, page: 2, page_size: 12 })
})

test('Берёт первый содержательный абзац для описания главной', () => {
  const html = '<h2>О магазине</h2><p>&nbsp;</p>'
    + '<P class="intro">Лекала <strong>PPF</strong>&nbsp;для авто.<br>Доставляем по России.</P>'
    + '<p>Второй абзац</p>'

  assert.equal(firstParagraphText(html), 'Лекала PPF для авто. Доставляем по России.')
})

test('Превращает HTML-сущности в обычный текст для метатега', () => {
  const html = '<p>Лекала &laquo;PPF&raquo; &amp; плёнка &#8212; &#x20bd; &lt;защита&gt;</p>'

  assert.equal(firstParagraphText(html), 'Лекала «PPF» & плёнка — ₽ <защита>')
})

test('Возвращает пустую строку, когда для метатега нет абзаца', () => {
  assert.equal(firstParagraphText('<h2>О магазине</h2><!-- <p>Черновик</p> --><p><br></p>'), '')
})

test('Ошибка вспомогательного запроса скрывает только его блок, включая старые данные', () => {
  const about = { content: '<p>О магазине</p>' }
  const categories = [{ name: 'Лекала' }]
  for (const statusCode of [404, 410, 500, 503]) {
    const error = { statusCode }
    assert.equal(home.homeSectionData(about, error), undefined)
    assert.equal(home.homeSectionData(categories, error), undefined)
    assert.equal(home.homeSectionData(categories, undefined), categories)
    assert.equal(home.homeSectionData(about, undefined), about)
  }
})
