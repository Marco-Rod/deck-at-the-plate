import type { PlayerCard } from '@/shared/api/types'

/** Posiciones que el dominio backend considera capaces de lanzar. */
export const PITCHER_POSITIONS = new Set(['P', 'SP', 'RP', 'SU', 'CP', 'CL', 'TWP'])

export function isPitcherPosition(position: string): boolean {
  return PITCHER_POSITIONS.has(position)
}

export function isPitcherCard(card: Pick<PlayerCard, 'position' | 'is_two_way'>): boolean {
  return card.is_two_way || isPitcherPosition(card.position)
}

/** Puede batear y lanzar. Una carta TWP sin el flag no tiene atributos de bateo. */
export function isTwoWayCard(card: Pick<PlayerCard, 'is_two_way'>): boolean {
  return Boolean(card.is_two_way)
}

/** Overall para comparar lanzadores: el de una carta de dos vías puede venir del bateo. */
export function pitchingOverall(card: Pick<PlayerCard, 'overall' | 'pitching_overall'>): number {
  return card.pitching_overall ?? card.overall
}

/** Overall para comparar bateadores: el de una carta de dos vías puede venir del pitcheo. */
export function battingOverall(card: Pick<PlayerCard, 'overall' | 'batting_overall'>): number {
  return card.batting_overall ?? card.overall
}

/** Etiqueta legible de franquicia; nunca exponer el UUID interno como texto principal. */
export function cardFranchiseLabel(card: Pick<PlayerCard, 'team_abbreviation' | 'team_name' | 'team_id'>): string {
  return card.team_abbreviation ?? card.team_name ?? '—'
}
