import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { discardGame, getPendingGame } from '@/features/lobby/api'
import { DiscardGameModal } from '@/features/lobby/components/DiscardGameModal'
import { clearPersistedGameState, markIntroShown } from '@/features/game/lib/persistence'
import { useOnlineStatus } from '@/offline/useOnlineStatus'
import { ApiError } from '@/shared/api/errors'
import { Button, Toast } from '@/shared/ui'
import type { GameSessionResponse } from '@/shared/api/types'

/**
 * Ofrece retomar o descartar la partida sin terminar. La fuente de verdad es el servidor:
 * los datos locales se borran al cerrar sesión y no existen en otro dispositivo.
 */
export function PendingGameCard() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const online = useOnlineStatus()
  const [game, setGame] = useState<GameSessionResponse | null>(null)
  const [failed, setFailed] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [discarding, setDiscarding] = useState(false)
  const [discardFailed, setDiscardFailed] = useState(false)
  const [notice, setNotice] = useState<string | null>(null)
  const closeNotice = useCallback(() => setNotice(null), [])

  useEffect(() => {
    if (!online) return
    let active = true
    getPendingGame()
      .then((pending) => {
        if (!active) return
        setGame(pending)
        setFailed(false)
      })
      .catch(() => {
        if (active) setFailed(true)
      })
    return () => {
      active = false
    }
  }, [online])

  const toast = <Toast open={notice !== null} message={notice ?? ''} onClose={closeNotice} />

  if (failed && !game) {
    return (
      <>
        <p
          role="status"
          className="mx-auto w-full max-w-7xl text-center font-vintage text-xs uppercase text-red-400"
        >
          {t('lobby.pending_error')}
        </p>
        {toast}
      </>
    )
  }
  if (!game) return toast

  const isHome = game.state_data.user_role !== 'AWAY'
  const userScore = isHome ? game.score_home : game.score_away
  const rivalScore = isHome ? game.score_away : game.score_home
  const rival =
    typeof game.state_data.rival_team_name === 'string' ? game.state_data.rival_team_name : 'CPU'

  const handleContinue = () => {
    // La previa ("Play Ball") es para partidas nuevas; aquí se vuelve directo al campo.
    markIntroShown(game.id)
    navigate(`/game/${game.id}`)
  }

  const handleDiscard = async () => {
    setDiscarding(true)
    setDiscardFailed(false)
    let finished = false
    try {
      await discardGame(game.id)
    } catch (error) {
      // Otra pestaña pudo descartarla (404) o terminarla (409): basta con recargar.
      const status = error instanceof ApiError ? error.status : 0
      finished = status === 409
      if (status !== 404 && !finished) {
        setDiscardFailed(true)
        setDiscarding(false)
        return
      }
    }
    void clearPersistedGameState()
    // El servidor solo ofrece la más reciente: puede quedar otra anterior.
    let next: GameSessionResponse | null = null
    let nextFailed = false
    try {
      next = await getPendingGame()
    } catch {
      nextFailed = true
    }
    setGame(next)
    setFailed(nextFailed)
    setConfirming(false)
    setDiscarding(false)
    if (finished) setNotice(t('lobby.discard_finished'))
    else setNotice(t(next ? 'lobby.discard_done_next' : 'lobby.discard_done'))
  }

  const score = t('lobby.pending_score', { userScore, rivalScore, rival })

  return (
    <>
      <section
        aria-labelledby="pending-game-title"
        className="lobby-glass-panel mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-3 rounded border border-koshien-gold p-3 shadow-scoreboard sm:border-2 sm:p-4"
      >
        <div className="min-w-0">
          <h2
            id="pending-game-title"
            className="font-vintage text-[10px] uppercase tracking-widest text-koshien-gold sm:text-xs"
          >
            {t('lobby.pending_title')}
          </h2>
          <p className="font-sports text-lg uppercase text-koshien-chalk sm:text-2xl">{score}</p>
          <p className="font-vintage text-[10px] uppercase text-koshien-cream/70 sm:text-xs">
            {t(game.is_top_inning ? 'lobby.pending_top' : 'lobby.pending_bottom', {
              inning: game.current_inning,
            })}
          </p>
        </div>
        <div className="flex w-full flex-col gap-2 sm:w-auto sm:flex-row-reverse">
          <Button
            size="lg"
            disabled={!online}
            onClick={handleContinue}
            className="w-full border border-koshien-gold bg-koshien-green text-koshien-gold hover:bg-koshien-light-green sm:w-auto"
          >
            {t('lobby.pending_continue')}
          </Button>
          <Button
            variant="ghost"
            size="lg"
            disabled={!online}
            onClick={() => {
              setDiscardFailed(false)
              setConfirming(true)
            }}
            className="w-full border border-koshien-border sm:w-auto"
          >
            {t('lobby.discard')}
          </Button>
        </div>
      </section>
      {confirming ? (
        <DiscardGameModal
          summary={score}
          busy={discarding}
          failed={discardFailed}
          onConfirm={() => void handleDiscard()}
          onCancel={() => setConfirming(false)}
        />
      ) : null}
      {toast}
    </>
  )
}
