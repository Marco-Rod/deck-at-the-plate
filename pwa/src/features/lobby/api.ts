import { http } from '@/shared/api/client'
import type {
  CreateGameRequest,
  GameHistoryResponse,
  GameSessionResponse,
} from '@/shared/api/types'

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

/** Descarta una partida sin terminar; no cuenta en el récord ni en el historial. */
export function discardGame(gameId: string): Promise<void> {
  return http.delete(`/api/v1/games/${gameId}`).then(() => undefined)
}

/** Récord total y una página de partidas terminadas, de la más reciente a la más antigua. */
export function getGameHistory(offset = 0): Promise<GameHistoryResponse> {
  return http
    .get<GameHistoryResponse>('/api/v1/games/history', { params: { offset } })
    .then((response) => response.data)
}
