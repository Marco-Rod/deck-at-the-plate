import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { getPendingGame } from '@/features/lobby/api'
import { isIntroShown } from '@/features/game/lib/persistence'
import type { GameSessionResponse } from '@/shared/api/types'
import '@/shared/lib/i18n'
import i18n from 'i18next'
import { PendingGameCard } from './PendingGameCard'

vi.mock('@/features/lobby/api', () => ({ getPendingGame: vi.fn() }))

const pending: GameSessionResponse = {
  id: 'game_abc',
  home_user_id: 'user-1',
  away_user_id: 'CPU_BOT',
  current_inning: 4,
  is_top_inning: false,
  outs: 2,
  balls: 3,
  strikes: 1,
  score_home: 5,
  score_away: 2,
  state_data: { user_role: 'HOME', rival_team_name: 'Águilas' },
}

function renderCard() {
  return render(
    <MemoryRouter initialEntries={['/lobby']}>
      <Routes>
        <Route path="/lobby" element={<PendingGameCard />} />
        <Route path="/game/:gameId" element={<p>campo</p>} />
      </Routes>
    </MemoryRouter>,
  )
}

beforeEach(async () => {
  vi.mocked(getPendingGame).mockReset()
  await i18n.changeLanguage('es')
})

describe('PendingGameCard', () => {
  it('muestra el marcador guardado y vuelve directo al campo', async () => {
    vi.mocked(getPendingGame).mockResolvedValue(pending)
    renderCard()

    expect(await screen.findByText('TÚ 5 – 2 Águilas')).toBeInTheDocument()
    expect(screen.getByText('BAJA DE LA ENTRADA 4')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'CONTINUAR PARTIDA' }))
    expect(screen.getByText('campo')).toBeInTheDocument()
    expect(isIntroShown('game_abc')).toBe(true)
  })

  it('pone primero las carreras del usuario cuando juega de visitante', async () => {
    vi.mocked(getPendingGame).mockResolvedValue({
      ...pending,
      state_data: { ...pending.state_data, user_role: 'AWAY' },
    })
    renderCard()
    expect(await screen.findByText('TÚ 2 – 5 Águilas')).toBeInTheDocument()
  })

  it('no muestra nada si no hay partida pendiente', async () => {
    vi.mocked(getPendingGame).mockResolvedValue(null)
    const { container } = renderCard()
    await waitFor(() => expect(getPendingGame).toHaveBeenCalled())
    expect(container).toBeEmptyDOMElement()
  })

  it('avisa si no se pudo comprobar', async () => {
    vi.mocked(getPendingGame).mockRejectedValue(new Error('500'))
    renderCard()
    expect(await screen.findByRole('status')).toHaveTextContent(/partida pendiente/)
  })
})
