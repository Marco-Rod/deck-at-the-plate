import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { getGameHistory } from '@/features/lobby/api'
import type { GameHistoryEntry } from '@/shared/api/types'
import '@/shared/lib/i18n'
import i18n from 'i18next'
import { RecentGames } from './RecentGames'

vi.mock('@/features/lobby/api', () => ({ getGameHistory: vi.fn() }))

const entry = (overrides: Partial<GameHistoryEntry>): GameHistoryEntry => ({
  id: 'game_1',
  mode: 'PVE',
  rival_name: 'Águilas',
  won: true,
  user_score: 5,
  rival_score: 2,
  finished_at: new Date().toISOString(),
  ...overrides,
})

beforeEach(async () => {
  vi.mocked(getGameHistory).mockReset()
  await i18n.changeLanguage('es')
})

afterEach(cleanup)

describe('RecentGames', () => {
  it('muestra 0–0 y ningún partido en una cuenta nueva', async () => {
    vi.mocked(getGameHistory).mockResolvedValue({ wins: 0, losses: 0, games: [], has_more: false })
    render(<RecentGames />)

    expect(await screen.findByText('0–0')).toBeInTheDocument()
    expect(screen.getByText('Aún no has terminado ningún partido.')).toBeInTheDocument()
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument()
  })

  it('muestra el récord y cada partida guardada', async () => {
    vi.mocked(getGameHistory).mockResolvedValue({
      wins: 1,
      losses: 1,
      games: [
        entry({}),
        entry({
          id: 'game_2',
          rival_name: null,
          won: false,
          user_score: 3,
          rival_score: 4,
          finished_at: null,
        }),
      ],
      has_more: false,
    })
    render(<RecentGames />)

    expect(await screen.findByText('1–1')).toBeInTheDocument()
    const [won, lost] = screen.getAllByRole('listitem')
    expect(won).toHaveTextContent('GÁguilasCPU•hoy5–2')
    expect(lost).toHaveTextContent('PCPUCPU3–4')
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('añade las partidas anteriores al pulsar "ver más"', async () => {
    vi.mocked(getGameHistory)
      .mockResolvedValueOnce({ wins: 2, losses: 0, games: [entry({})], has_more: true })
      .mockResolvedValueOnce({
        wins: 2,
        losses: 0,
        games: [entry({ id: 'game_0' })],
        has_more: false,
      })
    render(<RecentGames />)

    await userEvent.click(await screen.findByRole('button', { name: 'VER MÁS' }))

    expect(getGameHistory).toHaveBeenLastCalledWith(1)
    expect(screen.getAllByRole('listitem')).toHaveLength(2)
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('avisa si falla la carga, sin inventar un récord', async () => {
    vi.mocked(getGameHistory).mockRejectedValue(new Error('500'))
    render(<RecentGames />)

    expect(await screen.findByRole('status')).toHaveTextContent('No se pudo cargar tu historial.')
    expect(screen.queryByText(/\d–\d/)).not.toBeInTheDocument()
  })
})
