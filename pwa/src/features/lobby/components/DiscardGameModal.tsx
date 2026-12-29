import { useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Button } from '@/shared/ui'
import { useDialogFocus } from '@/shared/ui/useDialogFocus'

interface Props {
  /** Marcador de la partida, para que quede claro cuál se descarta. */
  summary: string
  busy: boolean
  failed: boolean
  onConfirm: () => void
  onCancel: () => void
}

/** Confirmación para descartar una partida. El foco inicial queda en «Conservar». */
export function DiscardGameModal({ summary, busy, failed, onConfirm, onCancel }: Props) {
  const { t } = useTranslation()
  const dialogRef = useRef<HTMLDivElement>(null)
  const close = busy ? undefined : onCancel
  useDialogFocus({ active: true, containerRef: dialogRef, onEscape: close })

  return (
    <div
      role="presentation"
      onClick={close}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
    >
      <div
        ref={dialogRef}
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="discard-game-title"
        aria-describedby="discard-game-description"
        tabIndex={-1}
        onClick={(event) => event.stopPropagation()}
        className="w-full max-w-md rounded-xl border-2 border-koshien-gold/50 bg-koshien-dark p-5 shadow-scoreboard"
      >
        <h2
          id="discard-game-title"
          className="mb-3 font-sports text-2xl uppercase text-koshien-chalk"
        >
          {t('lobby.discard_title')}
        </h2>
        <div id="discard-game-description" className="mb-5 space-y-2 text-koshien-cream">
          <p className="font-sports text-lg uppercase text-koshien-gold">{summary}</p>
          <p className="text-sm leading-relaxed">{t('lobby.discard_note')}</p>
        </div>
        {failed ? (
          <p role="alert" className="mb-4 text-sm text-red-400">
            {t('lobby.discard_error')}
          </p>
        ) : null}
        <div className="flex justify-end gap-3">
          <Button variant="secondary" disabled={busy} onClick={onCancel}>
            {t('lobby.discard_cancel')}
          </Button>
          <Button
            disabled={busy}
            onClick={onConfirm}
            className="bg-red-700 text-white hover:bg-red-800"
          >
            {t(busy ? 'lobby.discarding' : 'lobby.discard')}
          </Button>
        </div>
      </div>
    </div>
  )
}
