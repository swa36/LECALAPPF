import assert from 'node:assert/strict'
import test from 'node:test'

import { mapBlockedHint, withTimeout } from '../app/utils/yandexMaps.ts'

test('Карта, которая не ответила вовремя, считается незагруженной', async () => {
  await assert.rejects(withTimeout(new Promise(() => {}), 10), /timeout/)
  assert.equal(await withTimeout(Promise.resolve('ymaps'), 1000), 'ymaps')
  await assert.rejects(withTimeout(Promise.reject(new Error('ymaps')), 1000), /ymaps/)
})

test('В Firefox подсказка объясняет, как отключить защиту, в других браузерах — общая', () => {
  const firefox = 'Mozilla/5.0 (Android 15; Mobile; rv:146.0) Gecko/146.0 Firefox/146.0'
  const firefoxIos = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/146.0 Mobile/15E148 Safari/605.1.15'
  const chrome = 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36'
  assert.match(mapBlockedHint(firefox), /Firefox.*щит/)
  assert.match(mapBlockedHint(firefoxIos), /Firefox.*щит/)
  assert.doesNotMatch(mapBlockedHint(chrome), /Firefox/)
})
