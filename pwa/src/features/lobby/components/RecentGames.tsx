import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { getGameHistory } from '@/features/lobby/api'
import { formatGameDate } from '@/features/lobby/lib/formatGameDate'
import { useOnlineStatus } from '@/offline/useOnlineStatus'
import type { GameHistoryResponse } from '@/shared/api/types'

/** Récord y partidas terminadas del usuario, tal como están guardadas en el servidor. */
export function RecentGames() {
  const { t, i18n } = useTranslation()
  const online = useOnlineStatus()
  const [history, setHistory] = useState<GameHistoryResponse | null>(null)
  const [failed, setFailed] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)

  useEffect(() => {
    if (!online) return
    let active = true
    getGameHistory()
      .then((first) => {
        if (!active) return
        setHistory(first)
        setFailed(false)
      })
      .catch(() => {
        if (active) setFailed(true)
      })
    return () => {
      active = false
    }
  }, [online])

  const handleLoadMore = useCallback(() => {
    if (!history) return
    setLoadingMore(true)
    getGameHistory(history.games.length)
      .then((next) => {
        setHistory({ ...next, games: [...history.games, ...next.games] })
        setFailed(false)
      })
      .catch(() => setFailed(true))
      .finally(() => setLoadingMore(false))
  }, [history])

  const language = i18n.language ?? 'es'

  return (
    <section
      aria-labelledby="recent-games-title"
      className="lobby-glass-subpanel mb-3 overflow-hidden rounded border border-koshien-border/70 sm:mb-4"
    >
      <div className="flex items-center justify-between border-b border-koshien-border/70 bg-koshien-dark/35 px-2.5 py-2 sm:px-3">
        <div>
          <h2
            id="recent-games-title"
            className="block font-vintage text-[8px] uppercase tracking-[0.18em] text-koshien-gold sm:text-[10px]"
          >
            {t('lobby.recent_games')}
          </h2>
          <span className="font-vintage text-[7px] uppercase text-koshien-cream/70 sm:text-[8px]">
            {t('lobby.recent_games_subtitle')}
          </span>
        </div>
        {history ? (
          <span
            role="img"
            aria-label={t('lobby.record_label', { wins: history.wins, losses: history.losses })}
            className="rounded border border-koshien-gold/40 bg-koshien-green/50 px-2 py-1 font-sports text-xs text-koshien-gold sm:text-sm"
          >
            {history.wins}–{history.losses}
          </span>
        ) : null}
      </div>

      {history && history.games.length > 0 ? (
        <ul className="max-h-60 divide-y divide-koshien-border/40 overflow-y-auto">
          {history.games.map((game) => (
            <li
              key={game.id}
              className="grid grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-2 px-2.5 py-1.5 sm:px-3 sm:py-2"
            >
              <span
                className={`flex h-6 w-6 items-center justify-center rounded-sm border font-sports text-[10px] sm:h-7 sm:w-7 sm:text-xs ${
                  game.won
                    ? 'border-emerald-400/50 bg-emerald-950/60 text-emerald-300'
                    : 'border-red-400/50 bg-red-950/50 text-red-300'
                }`}
              >
                {t(game.won ? 'lobby.win_short' : 'lobby.loss_short')}
              </span>
              <div className="min-w-0">
                <div className="truncate font-sports text-xs uppercase text-koshien-chalk sm:text-sm">
                  {game.rival_name ?? 'CPU'}
                </div>
                <div className="flex items-center gap-1.5 font-vintage text-[7px] uppercase tracking-wider text-koshien-cream/70 sm:text-[8px]">
                  <span>{game.mode === 'PVE' ? 'CPU' : 'ONLINE'}</span>
                  {game.finished_at ? (
                    <>
                      <span>•</span>
                      <span>{formatGameDate(game.finished_at, language)}</span>
                    </>
                  ) : null}
                </div>
              </div>
              <span className="font-sports text-sm text-koshien-gold sm:text-base">
                {game.user_score}–{game.rival_score}
              </span>
            </li>
          ))}
        </ul>
      ) : null}

      {history && history.games.length === 0 ? (
        <p className="px-3 py-4 text-center font-vintage text-[10px] uppercase text-koshien-cream/70">
          {t('lobby.history_empty')}
        </p>
      ) : null}

      {failed ? (
        <p
          role="status"
          className="px-3 py-2 text-center font-vintage text-[10px] uppercase text-red-400"
        >
          {t('lobby.history_error')}
        </p>
      ) : null}

      {history?.has_more ? (
        <button
          type="button"
          disabled={!online || loadingMore}
          onClick={handleLoadMore}
          className="w-full border-t border-koshien-border/70 px-3 py-2 font-vintage text-[10px] uppercase tracking-widest text-koshien-gold transition-colors hover:bg-koshien-green/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-koshien-gold disabled:opacity-50"
        >
          {t('lobby.history_more')}
        </button>
      ) : null}
    </section>
  )
}
