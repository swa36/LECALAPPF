import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'
import test from 'node:test'

const root = join(import.meta.dirname, '..')

function* sourceFiles(dir: string): Generator<string> {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) yield* sourceFiles(path)
    else if (/\.(vue|ts)$/.test(entry.name)) yield path
  }
}

// Кириллица, записанная не в UTF-8, превращается в «???» или «\uFFFD» и тихо уходит на витрину.
test('В исходниках витрины нет потерянной кириллицы', () => {
  const broken = [...sourceFiles(join(root, 'app')), ...sourceFiles(join(root, 'server'))]
    .filter(path => /\?{3,}|\uFFFD/u.test(readFileSync(path, 'utf8')))
    .map(path => relative(root, path))
  assert.deepEqual(broken, [])
})
