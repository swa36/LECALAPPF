import assert from 'node:assert/strict'
import test from 'node:test'
import { detectPhoneCountry, formatPhone, nationalDigits, normalizePhone, phoneCountryFor } from '../app/utils/phone.ts'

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

/** Набор по одной клавише: поле каждый раз переформатирует то, что получилось. */
function typed(start: 'RU' | 'KZ' | 'BY', keys: string, withCountry = false) {
  let country = start
  let value = ''
  for (const key of keys) {
    country = phoneCountryFor(country, value + key)
    value = formatPhone(country, value + key)
  }
  return withCountry ? `${country} ${value}` : value
}

test('typing digit by digit with a leading 8 or country code gives the right number', () => {
  assert.equal(typed('RU', '89001234567'), '+7 (900) 123-45-67')
  assert.equal(typed('RU', '79001234567'), '+7 (900) 123-45-67')
  assert.equal(typed('RU', '9001234567'), '+7 (900) 123-45-67')
  assert.equal(typed('RU', '88001234567'), '+7 (800) 123-45-67')
  assert.equal(typed('KZ', '87011234567'), '+7 (701) 123-45-67')
  assert.equal(typed('KZ', '7011234567'), '+7 (701) 123-45-67')
  assert.equal(typed('BY', '80291234567'), '+375 (29) 123-45-67')
  assert.equal(typed('BY', '291234567'), '+375 (29) 123-45-67')
  assert.equal(typed('RU', '+79001234567'), '+7 (900) 123-45-67')
  assert.equal(typed('BY', '+375291234567'), '+375 (29) 123-45-67')
})

test('phoneCountryFor follows the dialled country code', () => {
  assert.equal(phoneCountryFor('BY', '+7'), 'RU')
  assert.equal(phoneCountryFor('BY', '+77'), 'KZ')
  assert.equal(phoneCountryFor('RU', '+375'), 'BY')
  assert.equal(phoneCountryFor('RU', '+37'), 'RU')
  assert.equal(phoneCountryFor('KZ', '+7'), 'KZ')
  assert.equal(phoneCountryFor('KZ', '+7 (9'), 'RU')
  assert.equal(phoneCountryFor('RU', '9001234567'), 'RU')
})

test('typing an international number switches the country as the code is dialled', () => {
  let country: 'RU' | 'KZ' | 'BY' = 'BY'
  let value = ''
  for (const key of '+77011234567') {
    value += key
    country = phoneCountryFor(country, value)
    value = formatPhone(country, value)
  }
  assert.deepEqual([country, value], ['KZ', '+7 (701) 123-45-67'])
  country = 'RU'
  value = ''
  for (const key of '+375291234567') {
    value += key
    country = phoneCountryFor(country, value)
    value = formatPhone(country, value)
  }
  assert.deepEqual([country, value], ['BY', '+375 (29) 123-45-67'])
})

test('a local 8 waits for the next digit to pick the country', () => {
  assert.equal(formatPhone('RU', '8'), '8')
  assert.equal(typed('BY', '87011234567', true), 'KZ +7 (701) 123-45-67')
  assert.equal(typed('BY', '89001234567', true), 'RU +7 (900) 123-45-67')
  assert.equal(typed('RU', '80291234567', true), 'BY +375 (29) 123-45-67')
  assert.equal(typed('KZ', '80291234567', true), 'BY +375 (29) 123-45-67')
  assert.equal(typed('RU', '87011234567', true), 'KZ +7 (701) 123-45-67')
  assert.equal(typed('KZ', '7011234567', true), 'KZ +7 (701) 123-45-67')
  assert.equal(typed('RU', '88001234567', true), 'RU +7 (800) 123-45-67')
})
