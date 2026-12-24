import type { BlockAPI, BlockToolConstructorOptions } from '@editorjs/editorjs'
import { button, el, ICONS, toolBlock } from './dom.ts'
import { errorText } from './errors.ts'
import type { BlogVideo } from './types.ts'

export interface VideoConfig {
  /** Какие площадки встраиваются, решает сервер. */
  resolve: (url: string) => Promise<BlogVideo>
  changed: () => void
}
interface VideoData { url?: string }

export default class VideoTool {
  static get toolbox() {
    return { title: 'Видео', icon: ICONS.video }
  }

  private config: VideoConfig
  private self: BlockAPI
  private url: string
  private root = toolBlock()

  constructor({ data, config, block }: BlockToolConstructorOptions<VideoData, VideoConfig>) {
    this.config = config!
    this.self = block
    this.url = data.url ?? ''
  }

  render() {
    if (this.url) void this.showPlayer()
    else this.showForm()
    return this.root
  }

  save(): VideoData {
    return { url: this.url }
  }

  validate(data: VideoData) {
    return Boolean(data.url)
  }

  private showForm() {
    const message = el('p', { class: 'be-error', role: 'alert' })
    const input = el('input', {
      class: 'be-input be-video-url', placeholder: 'Ссылка на Rutube, VK Видео или YouTube', 'aria-label': 'Ссылка на видео',
      onkeydown: (event: KeyboardEvent) => { if (event.key === 'Enter') void submit() },
    })
    const submit = async () => {
      const value = input.value.trim()
      if (!value || input.disabled) return
      input.disabled = true
      message.textContent = ''
      try {
        const video = await this.config.resolve(value)
        if (!this.root.contains(input)) return
        this.url = video.url
        await this.showPlayer(video)
        this.config.changed()
        this.self.dispatchChange()
      } catch (error) {
        input.disabled = false
        message.textContent = errorText(error, 'Не удалось проверить ссылку. Попробуйте ещё раз.')
      }
    }
    this.root.replaceChildren(input, el('div', { class: 'be-actions' },
      button('Вставить видео', () => { void submit() }),
      this.url ? button('Отмена', () => { void this.showPlayer() }, true) : null), message)
  }

  private async showPlayer(video?: BlogVideo) {
    const frame = el('div', { class: 'be-video' }, 'Загружаем видео…')
    this.root.replaceChildren(frame, button('Заменить видео', () => this.showForm(), true))
    try {
      const { src, provider } = video ?? await this.config.resolve(this.url)
      frame.replaceChildren(el('iframe', {
        src, title: `Видео — ${provider}`, allow: 'fullscreen; encrypted-media; picture-in-picture',
        referrerPolicy: 'strict-origin-when-cross-origin',
      }))
    } catch {
      frame.textContent = `Не удалось показать видео: ${this.url}`
    }
  }
}
