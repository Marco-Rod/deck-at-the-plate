import type { PlayerCard } from '@/shared/api/types'

/** Posiciones que el dominio backend considera capaces de lanzar. */
export const PITCHER_POSITIONS = new Set(['P', 'SP', 'RP', 'SU', 'CP', 'CL', 'TWP'])

export function isPitcherPosition(position: string): boolean {
  return PITCHER_POSITIONS.has(position)
}

export function isPitcherCard(card: Pick<PlayerCard, 'position' | 'is_two_way'>): boolean {
  return card.is_two_way || isPitcherPosition(card.position)
}

/** Etiqueta legible de franquicia; nunca exponer el UUID interno como texto principal. */
export function cardFranchiseLabel(card: Pick<PlayerCard, 'team_abbreviation' | 'team_name' | 'team_id'>): string {
  return card.team_abbreviation ?? card.team_name ?? '—'
}
