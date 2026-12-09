import assert from 'node:assert/strict'
import test from 'node:test'
import { mappablePoints } from '../app/utils/points.ts'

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
