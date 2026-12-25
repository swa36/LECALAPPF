import { errorKind } from './errors.ts'

type ArticleState = { revision: number, published: boolean, has_draft: boolean, modified_at: string | null }

/**
 * По чему видно, что выполнено именно это действие. Публикация правок и их отмена в соседней вкладке обе
 * оставляют статью без правок, но дату изменения меняет только публикация.
 */
const DONE = {
  publish: (before: ArticleState, after: ArticleState) => after.published && !after.has_draft
    && (!before.published || !before.has_draft || after.modified_at !== before.modified_at),
  unpublish: (before: ArticleState, after: ArticleState) => !after.published,
  discard: (before: ArticleState, after: ArticleState) => !after.has_draft && after.modified_at === before.modified_at,
}
export type ArticleAction = keyof typeof DONE

/**
 * Эти действия меняют номер правки. Если ответ потерялся, сервер мог всё выполнить, и запрос со старым номером
 * вернул бы ложный конфликт. Браузер при обрыве может повторить запрос и сам: тогда конфликт приходит сразу.
 * Поэтому исход выясняем, перечитав статью.
 */
export function createLostAnswer<State extends ArticleState>(read: () => Promise<State>) {
  let lost: { action: ArticleAction, before: ArticleState } | null = null

  /** Состояние статьи, если действие без ответа всё-таки выполнено; вызывать перед каждой записью. */
  async function settle(): Promise<State | null> {
    if (!lost) return null
    const { action, before } = lost
    const after = await read()
    // Номер прежний — запрос не дошёл или ещё выполняется: перед следующей записью проверим снова.
    if (after.revision !== before.revision) lost = null
    return after.revision === before.revision + 1 && DONE[action](before, after) ? after : null
  }

  return {
    settle,
    async run<Answer>(action: ArticleAction, before: ArticleState, send: () => Promise<Answer>) {
      lost = null
      try {
        return await send()
      } catch (error) {
        if (!['network', 'conflict'].includes(errorKind(error))) throw error
        lost = { action, before }
        const after = await settle()
        if (!after) throw error
        return after
      }
    },
  }
}
