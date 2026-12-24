import type { components } from '../types/api.d.ts'

type Schemas = components['schemas']
export type BlogImage = Schemas['BlogImage']
export type BlogItem = Schemas['BlogItem']
export type BlogOption = Schemas['BlogOption']
export type BlogVideo = Schemas['ProductVideo']
export type EditorArticle = Schemas['BlogEditorArticle']
export type EditorState = Schemas['BlogEditorState']
export type Coverage = Schemas['BlogCoverage']

/** Блок в том виде, в каком его хранит сервер (backend/blog/blocks.py). */
export type StoredBlock = { id: string, type: string, data: Record<string, any> }

export const LINK_KEYS = ['makes', 'car_models', 'generations', 'categories', 'products', 'for_all'] as const
export type ArticleLinks = Pick<EditorArticle, typeof LINK_KEYS[number]>

// Только эти типы и в accept: iPhone видит их и сам отдаёт HEIC как JPEG.
export const PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp']
