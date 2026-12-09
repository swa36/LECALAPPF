import { pageErrorTitles } from './apiError.ts'

export function slugSegment(value: unknown): string {
  if (typeof value !== 'string' || !/^[a-z0-9][a-z0-9_-]*$/i.test(value)) {
    throw createError({ statusCode: 404, message: pageErrorTitles[404], fatal: true })
  }
  return value
}
