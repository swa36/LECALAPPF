export function csrfHeader(cookieString: string): Record<string, string> {
  const prefix = 'csrftoken='
  const token = cookieString.split(';').map(cookie => cookie.trim())
    .find(cookie => cookie.startsWith(prefix))?.slice(prefix.length)
  return token ? { 'X-CSRFToken': token } : {}
}
