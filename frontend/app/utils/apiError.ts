export const pageErrorTitles = {
  404: 'Страница не найдена',
  410: 'Товар снят с продажи',
  503: 'Сайт временно недоступен',
} as const

interface PageError {
  statusCode: number
  redirect?: string
  message: string
}

export function toPageError(err: unknown): PageError {
  const error = err as {
    statusCode?: number
    status?: number
    response?: { status?: number }
    data?: { product_path?: unknown }
  } | null | undefined
  const status = error?.response?.status ?? error?.statusCode ?? error?.status
  const productPath = error?.data?.product_path

  if (status === 404 && typeof productPath === 'string' && /^\/(?!\/)[^\s\\]*$/u.test(productPath)) {
    return { statusCode: 301, redirect: productPath, message: 'Товар доступен по другому адресу' }
  }
  if (status === 400 || status === 404) {
    return { statusCode: 404, message: pageErrorTitles[404] }
  }
  if (status === 410) {
    return { statusCode: 410, message: pageErrorTitles[410] }
  }
  return { statusCode: 503, message: pageErrorTitles[503] }
}
