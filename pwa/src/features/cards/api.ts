import { http } from '@/shared/api/client'
import type { PlayerCard, TacticCardInfo } from '@/shared/api/types'

export function getCard(cardId: string): Promise<PlayerCard> {
  return http.get<PlayerCard>(`/api/v1/cards/${cardId}`).then((response) => response.data)
}

export function getTacticCards(): Promise<TacticCardInfo[]> {
  return http.get<TacticCardInfo[]>('/api/v1/cards/tactics').then((response) => response.data)
}
