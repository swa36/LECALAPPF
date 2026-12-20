import { addScriptNonce, cspHeaderName, cspPolicy, CSP_REPORT_PATH } from '../utils/csp'

export default defineNitroPlugin((nitroApp) => {
  const header = cspHeaderName(useRuntimeConfig().cspMode)
  nitroApp.hooks.hook('render:html', (html, { event }) => {
    const nonce = btoa(String.fromCharCode(...crypto.getRandomValues(new Uint8Array(16))))
    // Только теги, которые собирает сам Nuxt (head и конец body). Разметку страницы (html.body)
    // не трогаем: скрипт, попавший туда из данных, nonce не получит.
    html.head = html.head.map((chunk) => addScriptNonce(chunk, nonce))
    html.bodyAppend = html.bodyAppend.map((chunk) => addScriptNonce(chunk, nonce))
    setResponseHeader(event, header, cspPolicy(nonce))
    setResponseHeader(event, 'Reporting-Endpoints', `csp="${CSP_REPORT_PATH}"`)
  })
})
