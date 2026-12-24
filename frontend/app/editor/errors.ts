import { apiResponseStatus } from '../utils/apiError.ts'
import type { FailureKind } from './saveQueue.ts'

const KIND_BY_STATUS: Record<number, FailureKind> = {
  400: 'invalid', 401: 'denied', 403: 'forbidden', 404: 'missing', 409: 'conflict', 413: 'invalid',
}

/** Что делать с ошибкой запроса; смысл значений — в saveQueue.ts. */
export function errorKind(error: unknown): FailureKind {
  return KIND_BY_STATUS[apiResponseStatus(error) ?? 0] ?? 'network'
}

/** Сообщения сервера по полям: { title: '…', cover: '…' }. */
export function fieldErrors(error: unknown): Record<string, string> {
  if (apiResponseStatus(error) === 413) return { blocks: 'Статья слишком большая. Разделите её на две.' }
  const errors = (error as { data?: { errors?: unknown } } | null)?.data?.errors
  return errors && typeof errors === 'object' ? errors as Record<string, string> : {}
}

export function errorText(error: unknown, fallback: string): string {
  return Object.values(fieldErrors(error))[0] || fallback
}
