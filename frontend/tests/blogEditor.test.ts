import assert from 'node:assert/strict'
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import test, { type TestContext } from 'node:test'
import { setImmediate } from 'node:timers'

import { coverageLinks, fromEditor, htmlToText, toEditor } from '../app/editor/blocks.ts'
import { createDraftPatch } from '../app/editor/draftPatch.ts'
import { errorKind, errorText, fieldErrors } from '../app/editor/errors.ts'
import { createLostAnswer } from '../app/editor/lostAnswer.ts'
import { createSaveQueue, type SaveStatus } from '../app/editor/saveQueue.ts'
import type { ArticleLinks, StoredBlock } from '../app/editor/types.ts'

const tick = () => new Promise(resolve => setImmediate(resolve))
const settle = async () => { await tick(); await tick() }
const failure = (status: number, data: object = {}) => Object.assign(new Error(String(status)), { statusCode: status, data })

function setup(context: TestContext, options: Parameters<typeof createSaveQueue>[0]) {
  context.mock.timers.enable({ apis: ['setTimeout'] })
  const statuses: SaveStatus[] = []
  const queue = createSaveQueue({ delay: 2000, retryDelay: 5000, onStatus: status => statuses.push(status), ...options })
  const wait = async (ms: number) => {
    context.mock.timers.tick(ms)
    await settle()
  }
  return { statuses, queue, wait }
}

test('Editor.js попадает только в отложенную загрузку редактора', () => {
  let lazy = 0
  for (const file of readdirSync('app', { recursive: true, encoding: 'utf8' })) {
    if (!/\.(ts|vue)$/.test(file)) continue
    const code = readFileSync(join('app', file), 'utf8')
    // Типы стираются при сборке и покупателю не уходят.
    for (const line of code.split('\n')) {
      if (!/['"]@editorjs\//.test(line) || /^import type /.test(line)) continue
      assert.equal(file, join('editor', 'createEditor.ts'))
    }
    for (const match of code.matchAll(/['"][^'"\n]*\/createEditor(?:\.ts)?['"]/g)) {
      assert.match(code.slice(0, match.index), /\bimport\s*\(\s*$/, file)
      lazy++
    }
  }
  assert.equal(lazy, 1)
})

test('Сохранённые блоки проходят через редактор без изменений', () => {
  const stored: StoredBlock[] = [
    { id: 'a', type: 'paragraph', data: { text: 'Текст <b>жирный</b>' } },
    { id: 'b', type: 'header', data: { text: 'Зазор < 5 мм & люфт', level: 3 } },
    { id: 'c', type: 'list', data: { style: 'ordered', items: ['Раз', '<i>Два</i>'] } },
    { id: 'd', type: 'list', data: { style: 'ordered', items: ['Четыре'], start: 4 } },
    { id: 'e', type: 'warning', data: { text: 'A < B' } },
    { id: 'f', type: 'photo', data: { image: 7, caption: 'Замок' } },
    { id: 'g', type: 'product', data: { id: 5 } },
    { id: 'h', type: 'product', data: { id: 6 } },
  ]
  const photo = { id: 7, url: '/media/a.jpg', width: 10, height: 10 }
  const item = { id: 5, name: 'Плёнка', article: 'A', path: '/product/a/', image: null }
  const opened = toEditor(stored, [photo], [item])
  assert.deepEqual(opened[5]!.data.image, photo)
  assert.deepEqual(opened[6]!.data, item)
  assert.deepEqual(fromEditor(opened), stored)
})

test('Вложенные и пустые пункты становятся плоским списком', () => {
  const [list] = fromEditor([{
    id: 'a', type: 'list',
    data: { style: 'checklist', items: [{ content: 'Раз', items: [{ content: 'Два', items: [] }] }, { content: '<br>' }] },
  }])
  assert.deepEqual(list!.data, { style: 'unordered', items: ['Раз', 'Два'] })
  assert.equal(htmlToText('Шаг&nbsp;1<br><b>замок</b> &amp;lt;'), 'Шаг 1 замок &lt;')
})

test('Товар из текста считается в охвате, но не становится постоянной привязкой', () => {
  const links: ArticleLinks = {
    for_all: false, makes: [], car_models: [], generations: [], categories: [3], products: [1],
  }
  const blocks = [1, 2, 2].map(id => ({ id: String(id), type: 'product', data: { id } }))
  assert.deepEqual(coverageLinks(links, blocks).products, [1, 2])
  assert.deepEqual(links.products, [1])
})

test('Ошибки сервера: вид и сообщения по полям', () => {
  assert.equal(errorKind(failure(409)), 'conflict')
  assert.equal(errorKind(new Error('offline')), 'network')
  assert.equal(errorKind(failure(502)), 'network')
  assert.deepEqual(fieldErrors(failure(400, { errors: { title: 'Добавьте заголовок.' } })), { title: 'Добавьте заголовок.' })
  assert.equal(errorText(failure(500), 'Запасной текст'), 'Запасной текст')
})

test('Несколько правок подряд сохраняются один раз', async (context) => {
  let saves = 0
  const { queue, statuses, wait } = setup(context, { save: async () => { saves++ } })
  queue.change()
  await wait(1500)
  queue.change()
  await wait(1500)
  assert.equal(saves, 0)
  await wait(500)
  assert.equal(saves, 1)
  assert.equal(statuses.at(-1), 'saved')
  assert.equal(queue.hasUnsaved(), false)
})

test('Правка во время записи не теряется, запросы не накладываются', async (context) => {
  const releases: (() => void)[] = []
  const { queue, wait } = setup(context, { save: () => new Promise<void>(resolve => releases.push(resolve)) })
  queue.change()
  await wait(2000)
  queue.change()
  await wait(10_000)
  assert.equal(releases.length, 1)
  releases[0]!()
  await settle()
  assert.equal(queue.hasUnsaved(), true)
  await wait(2000)
  assert.equal(releases.length, 2)
})

test('После обрыва связи и после входа запись повторяется сама', async (context) => {
  for (const [kind, status, pause] of [['network', 'retrying', 5000], ['denied', 'denied', 15_000]] as const) {
    let works = false
    const { queue, statuses, wait } = setup(context, {
      classify: () => kind,
      save: async () => { if (!works) throw new Error(kind) },
    })
    queue.change()
    await wait(2000)
    assert.equal(statuses.at(-1), status)
    works = true
    await wait(pause)
    assert.equal(statuses.at(-1), 'saved')
    context.mock.timers.reset()
  }
})

test('Конфликт останавливает запись и публикацию насовсем', async (context) => {
  let saves = 0
  const { queue, statuses, wait } = setup(context, {
    classify: errorKind,
    save: async () => {
      saves++
      throw failure(409)
    },
  })
  queue.change()
  await wait(2000)
  queue.change()
  await wait(60_000)
  assert.equal(saves, 1)
  assert.equal(statuses.at(-1), 'conflict')
  await assert.rejects(queue.exclusive(() => assert.fail('публикация при конфликте')))
})

test('Отклонённая запись ждёт новой правки', async (context) => {
  let valid = false
  let saves = 0
  const { queue, statuses, wait } = setup(context, {
    classify: () => 'invalid',
    save: async () => {
      saves++
      if (!valid) throw new Error('400')
    },
  })
  queue.change()
  await wait(2000)
  await wait(60_000)
  assert.equal(saves, 1)
  valid = true
  queue.change()
  await wait(2000)
  assert.equal(statuses.at(-1), 'saved')
})

test('Автосохранение ждёт публикацию и потом отправляет то, что набрали за это время', async (context) => {
  const log: string[] = []
  let publish!: (value: string) => void
  const { queue, wait } = setup(context, { save: async () => { log.push('save') } })
  queue.change()
  const done = queue.exclusive(() => new Promise<string>((resolve) => { publish = resolve }))
  await settle()
  await settle()
  assert.deepEqual(log, ['save'])
  queue.change()
  await wait(60_000)
  assert.deepEqual(log, ['save'])
  publish('published')
  assert.equal(await done, 'published')
  await wait(2000)
  assert.deepEqual(log, ['save', 'save'])
})

test('Потерянный ответ: сначала повторяется тот же снимок, затем уходят новые правки', async () => {
  const draft = { revision: 1, blocks: [{ text: 'первый' }] }
  const sent: typeof draft[] = []
  const save = createDraftPatch(async (body: typeof draft) => {
    sent.push(body)
    if (sent.length === 1) throw new Error('offline')
    return { revision: sent.length }
  })
  const attempt = () => save(() => draft, state => Object.assign(draft, state))
  await assert.rejects(attempt(), /offline/)
  draft.blocks[0]!.text = 'второй'
  await attempt()
  assert.deepEqual(sent, [
    { revision: 1, blocks: [{ text: 'первый' }] },
    { revision: 1, blocks: [{ text: 'первый' }] },
    { revision: 2, blocks: [{ text: 'второй' }] },
  ])
})

test('Настоящий конфликт при повторе не зацикливает старый снимок', async () => {
  const sent: string[] = []
  const save = createDraftPatch(async ({ title }: { title: string }) => {
    sent.push(title)
    throw sent.length === 1 ? new Error('offline') : failure(409)
  })
  const attempt = (title: string) => save(() => ({ title }), () => assert.fail())
  await assert.rejects(attempt('первый'), /offline/)
  await assert.rejects(attempt('второй'), /409/)
  await assert.rejects(attempt('третий'), /409/)
  assert.deepEqual(sent, ['первый', 'первый', 'третий'])
})

test('Вход истёк на публикации: статус снимается первым же удачным действием', async (context) => {
  const { queue, statuses } = setup(context, { classify: errorKind, save: async () => {} })
  await assert.rejects(queue.exclusive(async () => { throw failure(401) }))
  assert.equal(statuses.at(-1), 'denied')
  assert.equal(queue.hasUnsaved(), false)
  await assert.rejects(queue.exclusive(async () => { throw new Error('offline') }))
  assert.equal(statuses.at(-1), 'denied')
  await queue.exclusive(async () => 'вход есть')
  assert.equal(statuses.at(-1), 'saved')
})

test('Конфликт на публикации останавливает автосохранение, отказ в публикации — нет', async (context) => {
  let saves = 0
  const { queue, statuses, wait } = setup(context, { classify: errorKind, save: async () => { saves++ } })
  await assert.rejects(queue.exclusive(async () => { throw failure(400) }))
  assert.equal(statuses.at(-1), 'saved')
  queue.change()
  await wait(2000)
  assert.equal(saves, 1)
  await assert.rejects(queue.exclusive(async () => { throw failure(409) }))
  assert.equal(statuses.at(-1), 'conflict')
  queue.change()
  await wait(60_000)
  assert.equal(saves, 1)
})

const LIVE = { revision: 5, published: true, has_draft: true, modified_at: '1' }
const PUBLISHED = { revision: 6, published: true, has_draft: false, modified_at: '2' }
const DISCARDED = { ...PUBLISHED, modified_at: '1' }

/** after — статья на сервере после запроса; offline — сколько следующих чтений оборвётся. */
function lostServer(after: typeof LIVE, { error = new Error('ответ потерян'), offline = 0 } = {}) {
  const server = { ...after }
  const lost = createLostAnswer(async () => {
    if (offline-- > 0) throw new Error('offline')
    return { ...server }
  })
  const act = (name: 'publish' | 'unpublish' | 'discard', before = LIVE) =>
    lost.run(name, before, async () => { throw error })
  return { server, lost, act }
}

test('Ответ потерялся, но сервер действие выполнил: это успех', async () => {
  // Браузер мог и сам повторить запрос: тогда вместо обрыва приходит конфликт с собственным действием.
  for (const error of [new Error('ответ потерян'), failure(409)]) {
    for (const [name, after] of [
      ['publish', PUBLISHED], ['discard', DISCARDED], ['unpublish', { ...LIVE, revision: 6, published: false }],
    ] as const) {
      const { lost, act } = lostServer(after, { error })
      assert.deepEqual(await act(name), after)
      assert.equal(await lost.settle(), null)
    }
  }
})

test('Первая публикация и повторная без правок тоже узнаются', async () => {
  assert.deepEqual(await lostServer(PUBLISHED).act('publish', { ...LIVE, published: false }), PUBLISHED)
  assert.deepEqual(await lostServer(DISCARDED).act('publish', { ...LIVE, has_draft: false }), DISCARDED)
})

test('Связи нет и после публикации: исход узнаём перед следующим запросом', async () => {
  for (const error of [new Error('ответ потерян'), failure(409)]) {
    const { lost, act } = lostServer(PUBLISHED, { error, offline: 2 })
    await assert.rejects(act('publish'), /offline/)
    await assert.rejects(lost.settle(), /offline/)
    assert.deepEqual(await lost.settle(), PUBLISHED)
    assert.equal(await lost.settle(), null)
  }
})

test('Сервер не успел выполнить публикацию: исход проверяется ещё раз', async () => {
  const { server, lost, act } = lostServer(LIVE)
  await assert.rejects(act('publish'), /ответ потерян/)
  assert.equal(await lost.settle(), null)
  Object.assign(server, PUBLISHED)
  assert.deepEqual(await lost.settle(), PUBLISHED)
})

test('Действие в другой вкладке за своё не принимаем', async () => {
  for (const [name, after] of [
    ['publish', DISCARDED], ['discard', PUBLISHED], ['publish', { ...LIVE, revision: 6 }],
    ['unpublish', { ...LIVE, revision: 6 }], ['publish', { ...PUBLISHED, revision: 7 }],
  ] as const) {
    const { lost, act } = lostServer(after, { error: failure(409) })
    await assert.rejects(act(name), /409/)
    assert.equal(await lost.settle(), null)
  }
})

test('Отказ сервера — это ответ: состояние статьи не перечитывается', async () => {
  const lost = createLostAnswer<typeof LIVE>(() => assert.fail('лишнее чтение'))
  await assert.rejects(lost.run('publish', LIVE, async () => { throw failure(400) }), /400/)
  assert.equal(await lost.settle(), null)
})
