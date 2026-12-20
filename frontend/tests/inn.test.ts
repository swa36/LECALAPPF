import assert from 'node:assert/strict'
import test from 'node:test'
import { checkInn, INN_CHECKSUM_ERROR, INN_REQUIRED, innDigits } from '../app/utils/inn.ts'

test('ИНН: организация и ИП с верными контрольными цифрами', () => {
  assert.deepEqual(checkInn('7707083893'), { ok: true, kind: 'organization' })
  assert.deepEqual(checkInn('4028001234'), { ok: true, kind: 'organization' })
  assert.deepEqual(checkInn('402916149469'), { ok: true, kind: 'entrepreneur' })
  assert.deepEqual(checkInn(' 402800123479 '), { ok: true, kind: 'entrepreneur' })
})

test('ИНН: неверная контрольная цифра', () => {
  for (const inn of ['7707083894', '4028001235', '402800123478', '402800123489', '1234567890', '123456789012']) {
    assert.deepEqual(checkInn(inn), { ok: false, error: INN_CHECKSUM_ERROR }, inn)
  }
})

test('ИНН: пусто и неверная длина', () => {
  assert.deepEqual(checkInn(''), { ok: false, error: INN_REQUIRED })
  assert.deepEqual(checkInn('40280012'), { ok: false, error: 'В ИНН 10 цифр у организации или 12 у ИП, сейчас 8.' })
  assert.deepEqual(checkInn('40280012345'), { ok: false, error: 'В ИНН 10 цифр у организации или 12 у ИП, сейчас 11.' })
  assert.equal(checkInn('402800123x').ok, false)
})

test('ИНН: поле оставляет только цифры, не больше 12', () => {
  assert.equal(innDigits(' 4028-001 234 '), '4028001234')
  assert.equal(innDigits('40280012347912345'), '402800123479')
})
