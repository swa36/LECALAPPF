import assert from 'node:assert/strict'
import test from 'node:test'

import { authReturnPath, fieldErrors, socialLoginError } from '../app/utils/authForm.ts'

test('Берёт первое сообщение поля и переносит общую ошибку формы', () => {
  assert.deepEqual(fieldErrors({
    email: ['Этот e-mail уже зарегистрирован', 'Другое сообщение'],
    non_field_errors: ['Проверьте данные'],
  }), {
    email: 'Этот e-mail уже зарегистрирован',
    form: 'Проверьте данные',
  })
})

test('Показывает detail как общую ошибку и пропускает ответ без сообщений', () => {
  assert.deepEqual(fieldErrors({ detail: 'Неверный e-mail или пароль' }), {
    form: 'Неверный e-mail или пароль',
  })
  assert.deepEqual(fieldErrors({ email: [], password: null }), {})
  assert.deepEqual(fieldErrors('<html>Ошибка сервера</html>'), {})
})

test('Сохраняет внутренний путь возврата с параметрами', () => {
  assert.equal(authReturnPath('/account/?tab=profile#phone'), '/account/?tab=profile#phone')
})

test('Отклоняет внешний и неоднозначный путь возврата', () => {
  for (const next of [undefined, ['/cart/'], 'https://example.com', '//example.com', '/\\example.com', '/\texample.com', '/./..//example.com']) {
    assert.equal(authReturnPath(next), '/account/')
  }
})

test('Объясняет ошибку входа через сервис и пропускает незнакомый код', () => {
  assert.match(socialLoginError('denied'), /отменили/)
  for (const code of [undefined, '', 'constructor', ['denied'], '<b>текст</b>']) {
    assert.equal(socialLoginError(code), '')
  }
})
