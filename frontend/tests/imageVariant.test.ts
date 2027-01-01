import assert from 'node:assert/strict'
import test from 'node:test'

import { imageSrcset, imageVariant } from '../app/utils/imageVariant.ts'

test('Фото из media → уменьшенная копия нужного размера', () => {
  assert.equal(imageVariant('/media/img/AA-1/1_301225.jpg', 'card', '/thumb'), '/thumb/card/img/AA-1/1_301225.jpg')
  assert.equal(imageVariant('https://lpff.ru/media/img/AA-1/main.JPG', 'large', '/thumb/'), '/thumb/large/img/AA-1/main.JPG')
})

test('Адаптивный srcset для фото товара строится только при активном imageProxy', () => {
  assert.equal(
    imageSrcset('/media/img/AA-1/main.jpg', '/thumb'),
    '/thumb/card/img/AA-1/main.jpg 640w, /thumb/large/img/AA-1/main.jpg 1600w',
  )
  assert.equal(imageSrcset('/media/img/AA-1/main.jpg', ''), undefined)
  assert.equal(imageSrcset('/media/video/a.mp4', '/thumb'), undefined)
})

test('Без прокси и для не-фото адрес не меняется', () => {
  assert.equal(imageVariant('/media/img/AA-1/1.jpg', 'card', ''), '/media/img/AA-1/1.jpg')
  assert.equal(imageVariant('/media/video/a.mp4', 'card', '/thumb'), '/media/video/a.mp4')
  assert.equal(imageVariant('/media/logo.svg', 'thumb', '/thumb'), '/media/logo.svg')
  assert.equal(imageVariant('https://cdn.example.com/x.jpg', 'thumb', '/thumb'), 'https://cdn.example.com/x.jpg')
  assert.equal(imageVariant('', 'thumb', '/thumb'), '')
})
