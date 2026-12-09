import type { components } from '~/types/api'

type MakeList = components['schemas']['MakeList']

function normalize(value: string): string {
  return value.toLowerCase().replaceAll('ё', 'е')
}

export function filterMakes(makes: MakeList[], query: string): MakeList[] {
  const search = normalize(query.trim())
  if (!search) return makes

  const prefixes: MakeList[] = []
  const matches: MakeList[] = []
  for (const make of makes) {
    const name = normalize(make.name)
    if (name.startsWith(search) || make.aliases?.some(alias => normalize(alias).startsWith(search))) {
      prefixes.push(make)
    } else if (name.includes(search) || normalize(make.slug).includes(search)) {
      matches.push(make)
    }
  }
  return prefixes.concat(matches)
}

export function selectCatalogMake(makes: MakeList[], selectedSlug: string | null, previous?: MakeList) {
  return makes.find(make => make.slug === selectedSlug) ?? makes[0] ?? previous
}
