import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { getPendingGame } from '@/features/lobby/api'
import { markIntroShown } from '@/features/game/lib/persistence'
import { useOnlineStatus } from '@/offline/useOnlineStatus'
import { Button } from '@/shared/ui'
import type { GameSessionResponse } from '@/shared/api/types'

/**
 * Ofrece retomar la partida sin terminar. La fuente de verdad es el servidor:
 * los datos locales se borran al cerrar sesión y no existen en otro dispositivo.
 */
export function PendingGameCard() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const online = useOnlineStatus()
  const [game, setGame] = useState<GameSessionResponse | null>(null)
  const [failed, setFailed] = useState(false)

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

  if (failed && !game) {
    return (
      <p
        role="status"
        className="mx-auto w-full max-w-7xl text-center font-vintage text-xs uppercase text-red-400"
      >
        {t('lobby.pending_error')}
      </p>
    )
  }
  if (!game) return null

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

  return (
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
        <p className="font-sports text-lg uppercase text-koshien-chalk sm:text-2xl">
          {t('lobby.pending_score', { userScore, rivalScore, rival })}
        </p>
        <p className="font-vintage text-[10px] uppercase text-koshien-cream/70 sm:text-xs">
          {t(game.is_top_inning ? 'lobby.pending_top' : 'lobby.pending_bottom', {
            inning: game.current_inning,
          })}
        </p>
      </div>
      <Button
        size="lg"
        disabled={!online}
        onClick={handleContinue}
        className="w-full border border-koshien-gold bg-koshien-green text-koshien-gold hover:bg-koshien-light-green sm:w-auto"
      >
        {t('lobby.pending_continue')}
      </Button>
    </section>
  )
}
