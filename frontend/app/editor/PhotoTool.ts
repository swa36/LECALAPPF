import type { API, BlockAPI, BlockToolConstructorOptions } from '@editorjs/editorjs'
import { button, el, ICONS, toolBlock } from './dom.ts'
import { errorText } from './errors.ts'
import { PHOTO_TYPES, type BlogImage } from './types.ts'

export interface PhotoConfig {
  upload: (file: File) => Promise<BlogImage>
  /** Пачка выбранных файлов раздаётся соседним блокам по ключам: File в данные Editor.js не положить. */
  queue: (file: File) => number
  take: (key: number) => File | undefined
  find: (id: number) => BlogImage | undefined
  src: (url: string) => string
  changed: () => void
}
interface PhotoData { image?: BlogImage, caption?: string, upload?: number }

export default class PhotoTool {
  static get toolbox() {
    return { title: 'Фото', icon: ICONS.photo }
  }

  static get pasteConfig() {
    // Только файлы: картинки со вставленной чужой страницы остались бы на чужом сервере.
    return { files: { mimeTypes: PHOTO_TYPES } }
  }

  private api: API
  private config: PhotoConfig
  private self: BlockAPI
  private image?: BlogImage
  private foreign: boolean
  private caption: string
  private pending?: File
  private captionInput?: HTMLInputElement
  private root = toolBlock()

  constructor({ data, api, config, block }: BlockToolConstructorOptions<PhotoData, PhotoConfig>) {
    this.api = api
    this.config = config!
    this.self = block
    // Блок, скопированный из другой статьи, приносит чужое фото, сервер его не примет.
    this.image = data.image && this.config.find(data.image.id)
    this.foreign = Boolean(data.image && !this.image)
    this.caption = data.caption ?? ''
    this.pending = data.upload ? this.config.take(data.upload) : undefined
  }

  render() {
    if (this.image) this.showPhoto(this.image)
    else if (this.pending) void this.upload(this.pending)
    else this.showDropZone(this.foreign ? 'Это фото из другой статьи, загрузите его заново.' : '')
    return this.root
  }

  save(): PhotoData {
    return { image: this.image, caption: this.captionInput?.value ?? this.caption }
  }

  // Блок без фото в статью не попадает.
  validate(data: PhotoData) {
    return Boolean(data.image)
  }

  onPaste(event: CustomEvent) {
    if (event.type === 'file') void this.upload(event.detail.file)
  }

  private showDropZone(error = '') {
    const input = el('input', {
      type: 'file', accept: PHOTO_TYPES.join(','), multiple: true, class: 'be-file',
      onchange: () => this.accept([...input.files ?? []]),
    })
    const zone = el('label', {
      class: 'be-drop',
      ondragover: (event: DragEvent) => event.preventDefault(),
      ondrop: (event: DragEvent) => {
        event.preventDefault()
        event.stopPropagation()
        this.accept([...event.dataTransfer?.files ?? []])
      },
    },
    input,
    el('strong', {}, 'Выберите фото'),
    el('span', {}, 'Можно сразу несколько: каждое встанет отдельным блоком'))
    this.root.replaceChildren(zone, ...(error ? [el('p', { class: 'be-error', role: 'alert' }, error)] : []))
  }

  private accept([first, ...rest]: File[]) {
    if (!first) return
    const index = this.api.blocks.getBlockIndex(this.self.id) ?? 0
    rest.forEach((file, shift) => {
      this.api.blocks.insert('photo', { upload: this.config.queue(file) }, {}, index + 1 + shift, false)
    })
    void this.upload(first)
  }

  private async upload(file: File) {
    const bar = el('progress', { max: 1 })
    this.root.replaceChildren(el('div', { class: 'be-uploading', role: 'status' }, `Загружаем «${file.name}»`, bar))
    try {
      this.image = await this.config.upload(file)
      this.showPhoto(this.image)
      this.config.changed()
      this.self.dispatchChange()
    } catch (error) {
      const text = errorText(error, `Не удалось загрузить «${file.name}». Проверьте связь.`)
      this.root.replaceChildren(el('div', { class: 'be-uploading be-failed' },
        el('p', { class: 'be-error', role: 'alert' }, text),
        button('Повторить', () => { void this.upload(file) }),
        button('Выбрать другое', () => this.showDropZone(), true)))
    }
  }

  private showPhoto(image: BlogImage) {
    this.captionInput = el('input', {
      class: 'be-input', value: this.caption, maxLength: 300, placeholder: 'Подпись к фото',
      'aria-label': 'Подпись к фото',
    })
    this.root.replaceChildren(
      el('img', { class: 'be-photo', src: this.config.src(image.url), width: image.width, height: image.height, alt: '' }),
      this.captionInput,
    )
  }
}
