import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

function read(relativePath: string): string {
  return readFileSync(new URL(`../${relativePath}`, import.meta.url), 'utf8')
}

test('Montserrat подключён локально, один стек шрифтов задан для темы, страницы и логотипа', () => {
  const config = read('nuxt.config.ts')
  assert.match(config, /css:\s*\[[^\]]*['"]@fontsource-variable\/montserrat['"]/)
  assert.doesNotMatch(config, /fonts\.(?:googleapis|gstatic)\.com/)
  for (const file of ['app/assets/storefront.css', 'app/components/LogoLekala.vue', 'app/plugins/vuetify.ts']) {
    assert.match(read(file), /'Montserrat Variable', 'Montserrat', sans-serif/)
  }
})
