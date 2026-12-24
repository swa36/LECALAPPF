import type { SaveStatus } from './saveQueue.ts'

// Интерфейс Editor.js на русском.
export const EDITOR_MESSAGES = {
  ui: {
    blockTunes: { toggler: { 'Click to tune': 'Действия с блоком', 'or drag to move': 'или перетащите' } },
    inlineToolbar: { converter: { 'Convert to': 'Превратить в' } },
    toolbar: { toolbox: { Add: 'Добавить блок' } },
    popover: { Filter: 'Найти', 'Nothing found': 'Ничего не найдено', 'Convert to': 'Превратить в' },
  },
  toolNames: {
    Text: 'Текст',
    Heading: 'Заголовок',
    List: 'Список',
    'Unordered List': 'Список',
    'Ordered List': 'Нумерованный список',
    Checklist: 'Список с галочками',
    Bold: 'Жирный',
    Italic: 'Курсив',
    Link: 'Ссылка',
  },
  tools: {
    link: { 'Add a link': 'Вставьте ссылку' },
    header: { 'Heading 2': 'Крупный', 'Heading 3': 'Мелкий' },
    list: {
      Unordered: 'Маркеры', Ordered: 'Номера', Checklist: 'Галочки', 'Start with': 'Начать с',
      'Counter type': 'Вид номеров',
    },
    stub: { 'The block can not be displayed correctly.': 'Этот блок не удалось показать.' },
  },
  blockTunes: {
    delete: { Delete: 'Удалить', 'Click to delete': 'Нажмите ещё раз' },
    moveUp: { 'Move up': 'Поднять' },
    moveDown: { 'Move down': 'Опустить' },
  },
}

export const SAVE_STATUS_TEXT: Record<SaveStatus, string> = {
  saved: 'сохранено',
  pending: 'есть несохранённые правки',
  saving: 'сохраняем…',
  retrying: 'нет связи, повторяем…',
  conflict: 'изменена в другой вкладке',
  denied: 'вход истёк',
  forbidden: 'нет доступа',
  missing: 'статья удалена',
  invalid: 'не сохранено',
}
