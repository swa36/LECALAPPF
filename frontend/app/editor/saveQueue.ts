/** Исход неудачной записи: network и denied повторяем сами, invalid ждёт новой правки, остальные окончательны. */
export type FailureKind = 'network' | 'denied' | 'invalid' | 'conflict' | 'forbidden' | 'missing'
export type SaveStatus = 'pending' | 'saving' | 'saved' | 'retrying' | Exclude<FailureKind, 'network'>

/** Автосохранение: одна запись за раз, через паузу после последней правки. */
export function createSaveQueue({
  save,
  classify = () => 'network',
  onStatus = () => {},
  delay = 2000,
  retryDelay = 5000,
}: {
  save: () => Promise<unknown>
  classify?: (error: unknown) => FailureKind
  onStatus?: (status: SaveStatus) => void
  delay?: number
  retryDelay?: number
}) {
  let timer: ReturnType<typeof setTimeout> | undefined
  let running: Promise<unknown> | null = null
  let dirty = false
  let stopped = false

  function schedule(ms: number) {
    clearTimeout(timer)
    timer = setTimeout(() => { run().catch(() => {}) }, ms)
  }

  function run(): Promise<unknown> {
    clearTimeout(timer)
    if (running) return running
    dirty = false
    onStatus('saving')
    running = Promise.resolve().then(save).then(() => {
      running = null
      if (!dirty) onStatus('saved')
      else if (!stopped) {
        onStatus('pending')
        schedule(delay)
      }
    }, (error: unknown) => {
      running = null
      const changed = dirty
      dirty = true
      const kind = classify(error)
      if (kind === 'network' || kind === 'denied') {
        onStatus(kind === 'network' ? 'retrying' : kind)
        if (!stopped) schedule(kind === 'network' ? retryDelay : retryDelay * 3)
      } else if (kind === 'invalid' && changed && !stopped) {
        onStatus('pending')
        schedule(delay)
      } else {
        stopped = stopped || kind !== 'invalid'
        onStatus(kind)
      }
      throw error
    })
    return running
  }

  /** Сохранить всё сейчас; отклоняется с ошибкой последней записи. */
  async function flush() {
    while (running || (dirty && !stopped)) await run()
    if (dirty) throw new Error('Правки не сохранены')
  }

  return {
    flush,
    /** Что-то изменилось. */
    change() {
      dirty = true
      if (stopped || running) return
      onStatus('pending')
      schedule(delay)
    },
    /**
     * Сохранить всё и выполнить действие, меняющее номер правки (публикация): автосохранение ждёт его,
     * иначе ушло бы со старым номером. Исход действия — тоже ответ на вопрос, пускает ли нас сервер.
     */
    async exclusive<T>(action: () => Promise<T>): Promise<T> {
      await flush()
      const current = Promise.resolve().then(action)
      running = current
      let outcome: SaveStatus | undefined = 'saved'
      try {
        return await current
      } catch (error) {
        const kind = classify(error)
        if (kind === 'network') outcome = undefined
        // invalid: действие отклонено, но сами правки уже сохранены.
        else if (kind !== 'invalid') {
          outcome = kind
          stopped = stopped || kind !== 'denied'
        }
        throw error
      } finally {
        running = null
        if (dirty && !stopped) {
          onStatus('pending')
          schedule(delay)
        } else if (outcome) onStatus(outcome)
      }
    },
    hasUnsaved: () => dirty || Boolean(running),
    /** Больше ничего не отправлять по таймеру. */
    stop() {
      stopped = true
      clearTimeout(timer)
    },
  }
}
