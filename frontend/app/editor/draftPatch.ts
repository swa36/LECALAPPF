import { errorKind } from './errors.ts'

/**
 * После обрыва сети сервер мог успеть принять правку. Поэтому сначала повторяем тот же снимок, на который
 * сервер ответит прежним номером, и только потом отправляем новое: иначе автор увидел бы ложный конфликт.
 */
export function createDraftPatch<Body extends object, State>(send: (body: Body) => Promise<State>) {
  let pending: Body | null = null

  async function patch(body: Body) {
    pending = null
    try {
      return await send(body)
    } catch (error) {
      if (errorKind(error) === 'network') pending = body
      throw error
    }
  }

  return async function save(read: () => Body | Promise<Body>, apply: (state: State) => void) {
    if (pending) apply(await patch(pending))
    // Снимок JSON отделяет отправленные блоки и привязки от следующих правок.
    apply(await patch(JSON.parse(JSON.stringify(await read()))))
  }
}
