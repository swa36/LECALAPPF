// Инструменты Editor.js работают с DOM напрямую.
type Child = Node | string | null | undefined | false

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K, props: Record<string, unknown> = {}, ...children: Child[]
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag)
  for (const [name, value] of Object.entries(props)) {
    if (name === 'class') node.className = String(value)
    else if (name.startsWith('on')) node.addEventListener(name.slice(2), value as EventListener)
    else if (name in node) Object.assign(node, { [name]: value })
    else node.setAttribute(name, String(value))
  }
  node.append(...children.filter(child => child != null && child !== false))
  return node
}

/**
 * Обёртка блока со своими полями ввода. Клавиши внутри полей не должны доходить до Editor.js:
 * Enter создал бы новый блок, Backspace удалил этот.
 */
export function toolBlock(...children: Child[]): HTMLDivElement {
  return el('div', { class: 'be-block', onkeydown: (event: Event) => event.stopPropagation() }, ...children)
}

export function button(text: string, onclick: () => void, quiet = false): HTMLButtonElement {
  return el('button', { type: 'button', class: quiet ? 'be-button be-quiet' : 'be-button', onclick }, text)
}

const svg = (body: string) => '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
  + ` stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`

export const ICONS = {
  photo: svg('<path d="M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.5 9h.01"/>'),
  video: svg('<path d="M4 6h16v12H4zM10 9l5 3-5 3z"/>'),
  product: svg('<path d="M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8"/>'),
  warning: svg('<path d="M12 4L2.5 20h19zM12 10v4M12 17h.01"/>'),
}
