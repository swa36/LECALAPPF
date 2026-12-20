import { cspReportLines } from '../utils/csp'

const MAX_BODY = 16 * 1024

// Отчёты браузеров о нарушениях CSP — в журнал витрины (/opt/lekala-data/logs/nuxt/nuxt.log), по строке
// на нарушение. Частоту ограничивает nginx. Ответ всегда 204: браузеру результат не нужен.
export default defineEventHandler(async (event) => {
  setResponseStatus(event, 204)
  const length = Number(getRequestHeader(event, 'content-length') || 0)
  if (length > MAX_BODY) return null
  const raw = await readRawBody(event, 'utf8').catch(() => undefined)
  if (!raw || raw.length > MAX_BODY) return null
  let payload: unknown
  try {
    payload = JSON.parse(raw)
  } catch {
    return null
  }
  for (const line of cspReportLines(payload)) console.warn(line)
  return null
})
