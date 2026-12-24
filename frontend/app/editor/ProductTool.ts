import type { BlockAPI, BlockToolConstructorOptions } from '@editorjs/editorjs'
import { button, el, ICONS, toolBlock } from './dom.ts'
import type { BlogItem } from './types.ts'

export interface ProductConfig {
  search: (word: string, signal: AbortSignal) => Promise<BlogItem[]>
  src: (url: string) => string
  changed: (item: BlogItem) => void
}
type ProductData = Partial<BlogItem>

/** Товар каталога: покупатель увидит карточку с ценой и кнопкой «В корзину». */
export default class ProductTool {
  static get toolbox() {
    return { title: 'Товар', icon: ICONS.product }
  }

  private config: ProductConfig
  private self: BlockAPI
  private product: ProductData
  private root = toolBlock()

  constructor({ data, config, block }: BlockToolConstructorOptions<ProductData, ProductConfig>) {
    this.config = config!
    this.self = block
    this.product = data
  }

  render() {
    if (this.product.id) this.showProduct()
    else this.showSearch()
    return this.root
  }

  save(): ProductData {
    return this.product
  }

  validate(data: ProductData) {
    return Boolean(data.id)
  }

  private showSearch() {
    const results = el('div', { class: 'be-results', role: 'status' })
    let timer: ReturnType<typeof setTimeout> | undefined
    let request: AbortController | undefined
    const input = el('input', {
      class: 'be-input', placeholder: 'Название или артикул товара', 'aria-label': 'Товар',
      oninput: () => {
        clearTimeout(timer)
        request?.abort()
        const word = input.value.trim()
        if (!word) {
          results.replaceChildren()
          return
        }
        const current = new AbortController()
        request = current
        timer = setTimeout(() => { void find(word, current.signal) }, 300)
      },
    })
    const find = async (word: string, signal: AbortSignal) => {
      try {
        const products = await this.config.search(word, signal)
        if (signal.aborted) return
        results.replaceChildren(...(products.length ? products.map(product => this.option(product)) : ['Ничего не найдено']))
      } catch {
        if (!signal.aborted) results.replaceChildren('Не удалось выполнить поиск. Попробуйте ещё раз.')
      }
    }
    this.root.replaceChildren(input, results)
  }

  private photo({ image }: ProductData) {
    return image ? el('img', { src: this.config.src(image), alt: '', width: 36, height: 48 }) : null
  }

  private option(product: BlogItem) {
    return el('button', { type: 'button', onclick: () => this.choose(product) },
      this.photo(product), el('span', {}, product.name, el('small', {}, product.article)))
  }

  private choose(product: BlogItem) {
    this.product = product
    this.showProduct()
    this.config.changed(product)
    this.self.dispatchChange()
  }

  private showProduct() {
    const { product } = this
    this.root.replaceChildren(el('div', { class: 'be-product' },
      this.photo(product),
      el('div', {},
        el('strong', {}, product.name ?? 'Товара больше нет в каталоге'),
        el('span', {}, product.article ? `Арт. ${product.article}` : 'Покупателю этот блок не виден')),
      button('Заменить', () => this.showSearch(), true)))
  }
}
