import assert from 'node:assert/strict'
import test from 'node:test'
import { detectPhoneCountry, formatPhone, nationalDigits, normalizePhone } from '../app/utils/phone.ts'

test('formatPhone masks Russian, Kazakh and Belarusian numbers as they are typed', () => {
  assert.equal(formatPhone('RU', ''), '')
  assert.equal(formatPhone('RU', '9'), '+7 (9')
  assert.equal(formatPhone('RU', '+7 (900'), '+7 (900')
  assert.equal(formatPhone('RU', '+7 (9001'), '+7 (900) 1')
  assert.equal(formatPhone('RU', '+7 (900) 123-45-678'), '+7 (900) 123-45-67')
  assert.equal(formatPhone('KZ', '7'), '+7 (7')
  assert.equal(formatPhone('KZ', '+7 (7011234567'), '+7 (701) 123-45-67')
  assert.equal(formatPhone('BY', '29'), '+375 (29')
  assert.equal(formatPhone('BY', '+375 (29) 1234567'), '+375 (29) 123-45-67')
})

test('formatPhone lets Backspace remove digits and the country code', () => {
  assert.equal(formatPhone('RU', '+7 ('), '+7')
  assert.equal(formatPhone('RU', '+'), '+')
  assert.equal(formatPhone('BY', '+375 ('), '+375')
  assert.equal(formatPhone('RU', 'abc'), '')
})

test('nationalDigits accepts pasted numbers with local prefixes', () => {
  assert.equal(nationalDigits('RU', '8 (900) 123-45-67'), '9001234567')
  assert.equal(nationalDigits('RU', '79001234567'), '9001234567')
  assert.equal(nationalDigits('KZ', '+7 701 123 45 67'), '7011234567')
  assert.equal(nationalDigits('BY', '80291234567'), '291234567')
  assert.equal(nationalDigits('BY', '375291234567'), '291234567')
})

test('detectPhoneCountry tells Kazakhstan from Russia by the first digit after +7', () => {
  assert.equal(detectPhoneCountry('+79001234567'), 'RU')
  assert.equal(detectPhoneCountry('+77011234567'), 'KZ')
  assert.equal(detectPhoneCountry('+375291234567'), 'BY')
  assert.equal(detectPhoneCountry('+7'), undefined)
  assert.equal(detectPhoneCountry('9001234567'), undefined)
})

test('normalizePhone returns only complete numbers of the three countries', () => {
  assert.equal(normalizePhone('+7 (900) 123-45-67'), '+79001234567')
  assert.equal(normalizePhone('+7 (701) 123-45-67'), '+77011234567')
  assert.equal(normalizePhone('+375 (29) 123-45-67'), '+375291234567')
  assert.equal(normalizePhone('8 (900) 572-92-29'), '+79005729229')
  assert.equal(normalizePhone('9005729229'), '+79005729229')
  assert.equal(normalizePhone('+7 (900) 123-45'), '')
  assert.equal(normalizePhone('+375 (29) 123-45-6'), '')
  assert.equal(normalizePhone('+380501234567'), '')
  assert.equal(normalizePhone('8 (900) abc-572-92-29'), '')
})
