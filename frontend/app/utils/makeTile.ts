export interface MakeTileImage {
  src: string
  kind: 'logo' | 'photo'
}

/** Плитка марки: логотип → фото машины из админки → название текстом (null). */
export function makeTileImage(
  make: { logo: string | null, photo: string | null },
  unavailable: Set<string>,
): MakeTileImage | null {
  if (make.logo && !unavailable.has(make.logo)) return { src: make.logo, kind: 'logo' }
  if (make.photo && !unavailable.has(make.photo)) return { src: make.photo, kind: 'photo' }
  return null
}
