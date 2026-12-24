// Единственный модуль, который тянет Editor.js. Подключайте его только через import():
// код редактора не должен попасть к покупателю.
import EditorJS, { type EditorConfig, type ToolConstructable } from '@editorjs/editorjs'
import Header from '@editorjs/header'
import EditorjsList from '@editorjs/list'
import { EDITOR_MESSAGES } from './messages.ts'
import PhotoTool, { type PhotoConfig } from './PhotoTool.ts'
import ProductTool, { type ProductConfig } from './ProductTool.ts'
import type { StoredBlock } from './types.ts'
import VideoTool, { type VideoConfig } from './VideoTool.ts'
import WarningTool from './WarningTool.ts'
import './editor.css'

const INLINE = ['bold', 'italic', 'link']
const tool = (value: unknown) => value as ToolConstructable

export default function createEditor({ holder, blocks, photo, video, product, onChange }: {
  holder: HTMLElement
  blocks: StoredBlock[]
  photo: PhotoConfig
  video: VideoConfig
  product: ProductConfig
  onChange: EditorConfig['onChange']
}) {
  return new EditorJS({
    holder,
    data: { blocks },
    placeholder: 'Пишите дальше или добавьте блок',
    minHeight: 120,
    inlineToolbar: INLINE,
    i18n: { messages: EDITOR_MESSAGES },
    onChange,
    tools: {
      header: {
        class: tool(Header),
        inlineToolbar: false,
        config: { levels: [2, 3], defaultLevel: 2, placeholder: 'Заголовок' },
      },
      list: {
        class: tool(EditorjsList),
        inlineToolbar: INLINE,
        config: { defaultStyle: 'unordered', maxLevel: 1, counterTypes: ['numeric'] },
        toolbox: [
          { title: 'Список', data: { style: 'unordered' } },
          { title: 'Нумерованный список', data: { style: 'ordered' } },
        ],
      },
      photo: { class: tool(PhotoTool), config: photo },
      video: { class: tool(VideoTool), config: video },
      product: { class: tool(ProductTool), config: product },
      warning: { class: tool(WarningTool) },
    },
  })
}
