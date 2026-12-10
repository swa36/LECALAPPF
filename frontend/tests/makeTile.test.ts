import assert from 'node:assert/strict'
import test from 'node:test'
import { makeTileImage } from '../app/utils/makeTile.ts'

const logo = '/media/vehicles/makes/aito.png'
const photo = '/media/vehicles/makes/photos/aito-1a2b3c4d.webp'

test('логотип важнее фото машины', () => {
  assert.deepEqual(makeTileImage({ logo, photo }, new Set()), { src: logo, kind: 'logo' })
})

test('без логотипа или если он не загрузился — фото машины', () => {
  assert.deepEqual(makeTileImage({ logo: null, photo }, new Set()), { src: photo, kind: 'photo' })
  assert.deepEqual(makeTileImage({ logo, photo }, new Set([logo])), { src: photo, kind: 'photo' })
})

test('ничего нет или всё недоступно — название текстом', () => {
  assert.equal(makeTileImage({ logo: null, photo: null }, new Set()), null)
  assert.equal(makeTileImage({ logo, photo }, new Set([logo, photo])), null)
})
