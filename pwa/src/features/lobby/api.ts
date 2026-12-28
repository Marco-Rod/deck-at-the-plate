import { http } from '@/shared/api/client'
import type { CreateGameRequest, GameSessionResponse } from '@/shared/api/types'

export function createGame(payload: CreateGameRequest): Promise<GameSessionResponse> {
  return http
    .post<GameSessionResponse>('/api/v1/games/create', payload)
    .then((response) => response.data)
}

/** Partida sin terminar más reciente del usuario, o null si no tiene ninguna. */
export function getPendingGame(): Promise<GameSessionResponse | null> {
  return http
    .get<GameSessionResponse | null>('/api/v1/games/pending')
    .then((response) => response.data)
}
