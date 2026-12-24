import type { BlockToolConstructorOptions } from '@editorjs/editorjs'
import { el, ICONS, toolBlock } from './dom.ts'

interface WarningData { text?: string }

/** Выделенное предупреждение: «Не лейте раствор на стыки». */
export default class WarningTool {
  static get toolbox() {
    return { title: 'Важно', icon: ICONS.warning }
  }

  private input: HTMLTextAreaElement

  constructor({ data }: BlockToolConstructorOptions<WarningData>) {
    this.input = el('textarea', {
      class: 'be-input', value: data.text ?? '', rows: 2, maxLength: 1000,
      placeholder: 'О чём предупредить покупателя', 'aria-label': 'Предупреждение',
    })
  }

  render() {
    return toolBlock(el('div', { class: 'be-warning' }, this.input))
  }

  save(): WarningData {
    return { text: this.input.value }
  }

  validate(data: WarningData) {
    return Boolean(data.text?.trim())
  }
}
