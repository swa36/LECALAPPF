import assert from 'node:assert/strict'
import test from 'node:test'
import { firstParagraphText } from '../app/utils/home.ts'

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
