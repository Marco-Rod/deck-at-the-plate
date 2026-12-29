import { cleanup, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { discardGame, getPendingGame } from '@/features/lobby/api'
import { isIntroShown } from '@/features/game/lib/persistence'
import { ApiError } from '@/shared/api/errors'
import type { GameSessionResponse } from '@/shared/api/types'
import '@/shared/lib/i18n'
import i18n from 'i18next'
import { PendingGameCard } from './PendingGameCard'

vi.mock('@/features/lobby/api', () => ({ discardGame: vi.fn(), getPendingGame: vi.fn() }))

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
  vi.mocked(discardGame).mockReset()
  await i18n.changeLanguage('es')
})

afterEach(cleanup)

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

  async function openDiscard() {
    renderCard()
    await userEvent.click(await screen.findByRole('button', { name: 'DESCARTAR' }))
    return within(screen.getByRole('alertdialog'))
  }

  it('pide confirmación y conserva la partida si se cancela', async () => {
    vi.mocked(getPendingGame).mockResolvedValue(pending)
    const dialog = await openDiscard()
    expect(dialog.getByText('TÚ 5 – 2 Águilas')).toBeInTheDocument()

    await userEvent.click(dialog.getByRole('button', { name: 'CONSERVAR' }))
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(discardGame).not.toHaveBeenCalled()
    expect(screen.getByText('TÚ 5 – 2 Águilas')).toBeInTheDocument()
  })

  it('descarta la partida y quita la tarjeta', async () => {
    vi.mocked(getPendingGame).mockResolvedValueOnce(pending).mockResolvedValueOnce(null)
    vi.mocked(discardGame).mockResolvedValue()
    const dialog = await openDiscard()
    await userEvent.click(dialog.getByRole('button', { name: 'DESCARTAR' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Partida descartada.')
    expect(discardGame).toHaveBeenCalledWith('game_abc')
    expect(screen.queryByText('PARTIDA PENDIENTE')).not.toBeInTheDocument()
  })

  it('avisa si queda otra partida pendiente anterior', async () => {
    vi.mocked(getPendingGame)
      .mockResolvedValueOnce(pending)
      .mockResolvedValueOnce({ ...pending, id: 'game_old', score_home: 1 })
    vi.mocked(discardGame).mockResolvedValue()
    const dialog = await openDiscard()
    await userEvent.click(dialog.getByRole('button', { name: 'DESCARTAR' }))

    expect(await screen.findByRole('status')).toHaveTextContent(/Tienes otra sin terminar/)
    expect(screen.getByText('TÚ 1 – 2 Águilas')).toBeInTheDocument()
  })

  it('si falla, conserva la partida y permite reintentar', async () => {
    vi.mocked(getPendingGame).mockResolvedValue(pending)
    vi.mocked(discardGame).mockRejectedValue(new ApiError(500, 'error'))
    const dialog = await openDiscard()
    await userEvent.click(dialog.getByRole('button', { name: 'DESCARTAR' }))

    expect(await dialog.findByRole('alert')).toHaveTextContent(/No se pudo descartar/)
    expect(dialog.getByRole('button', { name: 'DESCARTAR' })).toBeEnabled()
  })

  it('si ya se había descartado en otra pestaña, actualiza la tarjeta', async () => {
    vi.mocked(getPendingGame).mockResolvedValueOnce(pending).mockResolvedValueOnce(null)
    vi.mocked(discardGame).mockRejectedValue(new ApiError(404, 'no existe'))
    const dialog = await openDiscard()
    await userEvent.click(dialog.getByRole('button', { name: 'DESCARTAR' }))

    await waitFor(() => expect(screen.queryByText('PARTIDA PENDIENTE')).not.toBeInTheDocument())
  })

  it('si ya había terminado en otra pestaña, no dice que se descartó', async () => {
    vi.mocked(getPendingGame).mockResolvedValueOnce(pending).mockResolvedValueOnce(null)
    vi.mocked(discardGame).mockRejectedValue(new ApiError(409, 'terminada'))
    const dialog = await openDiscard()
    await userEvent.click(dialog.getByRole('button', { name: 'DESCARTAR' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Esa partida ya había terminado.')
  })
})
