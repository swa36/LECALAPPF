import assert from 'node:assert/strict'
import test from 'node:test'
import { carriersFor, cheapestTariffs, courierAddress, deliveryDays, mappablePoints, pickCarrier, pointsCount, tariffLabel } from '../app/utils/points.ts'
import { formatCartPrice } from '../app/utils/cart.ts'

const point = (code: string, lat: number | null, lon: number | null) => ({ code, provider: 'dpd', address: code, lat, lon, work_time: '' })

test('карта: пункты без координат и с координатами далеко от города не ставятся', () => {
  const points = [
    point('A', 54.56, 36.26), point('B', 54.49, 36.2), point('C', 54.52, 36.3),
    point('ANT', -81.25, -104.03), point('NONE', null, null),
  ]
  assert.deepEqual(mappablePoints(points).map(item => item.code), ['A', 'B', 'C'])
})

test('карта: пункты одного города остаются все', () => {
  const points = [point('A', 54.56, 36.26), point('B', 55.1, 36.9)]
  assert.deepEqual(mappablePoints(points).map(item => item.code), ['A', 'B'])
})

test('карта: пустой список', () => {
  assert.deepEqual(mappablePoints([]), [])
})

const carrier = (key: string, door = true, point = true) => ({ key, name: key.toUpperCase(), door, point })
const tariff = (provider: string, id: number, price: number, days_min: number | null = 2, days_max: number | null = 4) =>
  ({ id, provider, provider_name: provider, name: `Тариф ${id}`, price, days_min, days_max, to_point: true })

test('ТК: по умолчанию СДЭК, иначе первая из админки; выбранная сохраняется', () => {
  const carriers = [carrier('dpd'), carrier('cdek'), carrier('rupost')]
  assert.equal(pickCarrier(carriers), 'cdek')
  assert.equal(pickCarrier(carriers, 'rupost'), 'rupost')
  assert.equal(pickCarrier([carrier('dpd'), carrier('rupost')]), 'dpd')
  assert.equal(pickCarrier([carrier('dpd')], 'cdek'), 'dpd')
  assert.equal(pickCarrier([]), undefined)
})

test('ТК: только те, что возят выбранным способом', () => {
  const carriers = [carrier('cdek'), carrier('rupost', true, false), carrier('dpd', false, true)]
  assert.deepEqual(carriersFor(carriers, 'point').map(item => item.key), ['cdek', 'dpd'])
  assert.deepEqual(carriersFor(carriers, 'courier').map(item => item.key), ['cdek', 'rupost'])
})

test('тарифы: самый дешёвый у каждой ТК, при равной цене — быстрее', () => {
  const best = cheapestTariffs([
    tariff('cdek', 1, 500), tariff('cdek', 2, 390), tariff('dpd', 3, 450, 3, 6), tariff('dpd', 4, 450, 1, 2),
  ])
  assert.deepEqual(Object.fromEntries(Object.entries(best).map(([key, value]) => [key, value.id])), { cdek: 2, dpd: 4 })
})

test('тарифы: подпись цены и срока', () => {
  assert.equal(tariffLabel(tariff('cdek', 1, 390)), `≈ ${formatCartPrice(390)} · 2–4 дн.`)
  assert.equal(tariffLabel(tariff('cdek', 1, 390, 3, 3)), `≈ ${formatCartPrice(390)} · 3 дн.`)
  assert.equal(tariffLabel(tariff('cdek', 1, 390, null, null)), `≈ ${formatCartPrice(390)}`)
  assert.equal(tariffLabel(undefined), 'Стоимость уточнит менеджер')
  assert.equal(deliveryDays({ days_min: null, days_max: 5 }), '5 дн.')
})

test('адрес курьеру: квартира или офис дописываются к дому', () => {
  assert.equal(courierAddress('г Калуга, ул Кирова, д 1', '12'), 'г Калуга, ул Кирова, д 1, кв. 12')
  assert.equal(courierAddress('г Калуга, ул Кирова, д 1', '12а'), 'г Калуга, ул Кирова, д 1, кв. 12а')
  assert.equal(courierAddress('г Калуга, ул Кирова, д 1', 'офис 305'), 'г Калуга, ул Кирова, д 1, офис 305')
  assert.equal(courierAddress(' г Калуга, ул Кирова, д 1 ', ' '), 'г Калуга, ул Кирова, д 1')
  assert.equal(courierAddress('', '12'), '')
})

test('число пунктов прописью', () => {
  assert.deepEqual([1, 2, 5, 11, 12, 21, 104, 111].map(pointsCount), [
    '1 пункт', '2 пункта', '5 пунктов', '11 пунктов', '12 пунктов', '21 пункт', '104 пункта', '111 пунктов',
  ])
})
