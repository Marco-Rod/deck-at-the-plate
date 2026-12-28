import { useRef, useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { useTranslation } from 'react-i18next'
import type { PlayerGameData } from '@/shared/api/types'
import { useDialogFocus } from '@/shared/ui/useDialogFocus'
import styles from '../../pages/StadiumPage.module.css'

interface BullpenPitcher extends PlayerGameData {
  already_used?: boolean
}

interface ChangePitcherModalProps {
  isOpen: boolean
  onClose: () => void
  currentPitcher: PlayerGameData | null
  availablePitchers: BullpenPitcher[]
  onConfirm: (newPitcherId: string) => Promise<void>
  isLoading?: boolean
}

const RARITY_COLOR: Record<string, string> = {
  DIAMOND: 'text-cyan-300',
  GOLD: 'text-koshien-gold',
  SILVER: 'text-slate-300',
  BRONZE: 'text-orange-400',
  COMMON: 'text-[#A89968]',
}

export function ChangePitcherModal({
  isOpen,
  onClose,
  currentPitcher,
  availablePitchers,
  onConfirm,
  isLoading = false,
}: ChangePitcherModalProps) {
  const { t } = useTranslation()
  const [selectedPitcherId, setSelectedPitcherId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const dialogRef = useRef<HTMLDivElement>(null)
  useDialogFocus({
    active: isOpen,
    containerRef: dialogRef,
    onEscape: isLoading ? undefined : onClose,
  })

  const handleConfirm = async () => {
    if (!selectedPitcherId) {
      setError(t('game.select_pitcher_error'))
      return
    }
    if (selectedPitcherId === currentPitcher?.id) {
      setError(t('game.different_pitcher_error'))
      return
    }
    try {
      setError(null)
      await onConfirm(selectedPitcherId)
      onClose()
    } catch {
      setError(t('game.change_error'))
    }
  }

  const selectedPitcher = availablePitchers.find((p) => p.id === selectedPitcherId)
  const freshCount = availablePitchers.filter((p) => !p.already_used).length

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
            className="fixed inset-0 z-50 bg-black/75"
          />

          <motion.div
            initial={{ opacity: 0, scale: 0.95, y: 16 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.95, y: 16 }}
            transition={{ duration: 0.18 }}
            className="pointer-events-none fixed inset-0 z-50 flex items-center justify-center p-4"
          >
            <div
              ref={dialogRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby="change-pitcher-title"
              tabIndex={-1}
              className={`pointer-events-auto w-full max-w-3xl ${styles.pitcherModalSurface}`}
            >
              <div className={`${styles.pitcherModalHeader} flex items-center justify-between px-6 py-4`}>
                <h2 id="change-pitcher-title" className={styles.pitcherModalTitle}>
                  {t('game.change_pitcher_title')}
                </h2>
                <button
                  type="button"
                  aria-label={t('game.cancel')}
                  onClick={onClose}
                  disabled={isLoading}
                  className={styles.pitcherModalClose}
                >
                  ✕
                </button>
              </div>

              <div className={`${styles.pitcherModalBody} flex flex-col gap-0 md:flex-row`}>
                <div className="flex flex-shrink-0 flex-col gap-4 px-5 py-4 md:w-56">
                  <div>
                    <p className={styles.pitcherModalLabel}>
                      {t('game.on_mound')}
                    </p>
                    <PitcherMiniCard pitcher={currentPitcher} dimmed />
                  </div>
                  <div>
                    <p className={styles.pitcherModalLabel}>
                      {t('game.selected')}
                    </p>
                    {selectedPitcher ? (
                      <PitcherMiniCard pitcher={selectedPitcher} highlight />
                    ) : (
                      <div className={styles.pitcherSelectionEmpty}>
                        {t('game.choose_pitcher')}
                      </div>
                    )}
                  </div>
                </div>

                <div className="min-h-0 flex-1 px-5 py-4">
                  <p className={styles.pitcherModalLabel}>
                    {t('game.bullpen')}{' '}
                    <span className="text-koshien-cream">{freshCount}</span> {t('game.available')}
                    {availablePitchers.length > freshCount && (
                      <span className="text-[#A89968]">
                        {' '}· {availablePitchers.length - freshCount} {t('game.already_used_count')}
                      </span>
                    )}
                  </p>

                  {availablePitchers.length === 0 ? (
                    <div className="flex h-32 items-center justify-center font-vintage text-sm text-[#A89968]">
                      {t('game.no_bullpen')}
                    </div>
                  ) : (
                    <div className={`${styles.bullpenGrid} grid grid-cols-1 sm:grid-cols-2`}>
                      {availablePitchers.map((pitcher) => {
                        const isSelected = selectedPitcherId === pitcher.id
                        const isUsed = !!pitcher.already_used
                        const rarityClass = RARITY_COLOR[pitcher.rarity || 'COMMON'] || RARITY_COLOR.COMMON
                        const pitchStats = pitcher.stats?.slice(0, 3) ?? []

                        return (
                          <motion.button
                            key={pitcher.id}
                            type="button"
                            onClick={() => !isUsed && setSelectedPitcherId(pitcher.id)}
                            whileTap={isUsed ? {} : { scale: 0.97 }}
                            disabled={isUsed}
                            className={`${styles.bullpenPitcher} ${
                              isUsed
                                ? styles.bullpenPitcherUsed
                                : isSelected
                                  ? styles.bullpenPitcherSelected
                                  : ''
                            }`}
                          >
                            <div className="mb-1 flex items-center justify-between gap-2">
                              <span
                                className={`truncate text-sm font-bold leading-tight ${
                                  isUsed ? 'text-[#5A5A5A]' : 'text-koshien-cream'
                                }`}
                              >
                                #{pitcher.number} {pitcher.name}
                              </span>
                              <span
                                className={`flex-shrink-0 text-lg font-black ${
                                  isUsed ? 'text-[#4A4A4A]' : 'text-koshien-gold'
                                }`}
                              >
                                {pitcher.overall}
                              </span>
                            </div>

                            <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[11px]">
                              <span
                                className={`rounded px-1.5 py-0.5 font-vintage text-[10px] font-bold ${
                                  isUsed ? 'bg-[#2A2A2A] text-[#555]' : 'bg-koshien-gold/20 text-koshien-gold'
                                }`}
                              >
                                {pitcher.position}
                              </span>
                              {isUsed ? (
                                <span className="font-vintage text-[10px] font-bold tracking-wide text-red-500/70">
                                  {t('game.your_used')}
                                </span>
                              ) : (
                                <span className={`font-vintage ${rarityClass}`}>{pitcher.rarity}</span>
                              )}
                            </div>

                            {!isUsed && pitchStats.length > 0 && (
                              <div className="flex gap-3 font-vintage text-[10px] text-[#A89968]">
                                {pitchStats.map((stat) => (
                                  <span key={stat.label}>
                                    <span className="text-koshien-gold/70">{stat.label}</span>{' '}
                                    <span className="text-koshien-cream">{stat.val}</span>
                                  </span>
                                ))}
                              </div>
                            )}

                            {isSelected && !isUsed && (
                              <span className="absolute top-2 right-2 text-xs text-koshien-gold">✔</span>
                            )}
                          </motion.button>
                        )
                      })}
                    </div>
                  )}
                </div>
              </div>

              <div className={`${styles.pitcherModalFooter} flex flex-col items-center gap-3 px-6 py-4 sm:flex-row`}>
                <AnimatePresence>
                  {error && (
                    <motion.p
                      role="alert"
                      initial={{ opacity: 0, x: -8 }}
                      animate={{ opacity: 1, x: 0 }}
                      exit={{ opacity: 0 }}
                      className="flex-1 font-vintage text-sm text-red-400"
                    >
                      ⚠ {error}
                    </motion.p>
                  )}
                </AnimatePresence>
                <div className="ml-auto flex gap-3">
                  <button
                    type="button"
                    onClick={onClose}
                    disabled={isLoading}
                      className={styles.pitcherModalCancel}
                  >
                    {t('game.cancel')}
                  </button>
                  <motion.button
                    type="button"
                    onClick={handleConfirm}
                    disabled={isLoading || !selectedPitcherId || selectedPitcherId === currentPitcher?.id}
                    whileHover={{ scale: 1.03 }}
                    whileTap={{ scale: 0.97 }}
                      className={styles.pitcherModalConfirm}
                  >
                    {isLoading ? (
                      <span className="flex items-center gap-2">
                        <span className="inline-block animate-spin">⟳</span>
                        {t('game.changing')}
                      </span>
                    ) : (
                      t('game.confirm_change')
                    )}
                  </motion.button>
                </div>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  )
}

interface PitcherMiniCardProps {
  pitcher: PlayerGameData | null
  highlight?: boolean
  dimmed?: boolean
}

function PitcherMiniCard({ pitcher, highlight = false, dimmed = false }: PitcherMiniCardProps) {
  if (!pitcher) return null
  const rarityClass = RARITY_COLOR[pitcher.rarity || 'COMMON'] || RARITY_COLOR.COMMON

  return (
    <div
      className={`${styles.miniPitcherCard} ${highlight ? styles.miniPitcherCardSelected : ''} ${
        dimmed ? styles.miniPitcherCardDimmed : ''
      }`}
    >
      <div className="mb-1 flex items-center justify-between gap-2">
        <span className={`truncate text-sm font-bold ${dimmed ? 'text-[#A89968]' : 'text-koshien-cream'}`}>
          #{pitcher.number} {pitcher.name}
        </span>
        <span className={`flex-shrink-0 text-lg font-black text-koshien-gold`}>
          {pitcher.overall}
        </span>
      </div>
      <div className="flex items-center gap-2 text-[10px]">
        <span className="rounded bg-koshien-gold/15 px-1.5 py-0.5 font-vintage font-bold text-koshien-gold">
          {pitcher.position}
        </span>
        <span className={`font-vintage ${rarityClass}`}>{pitcher.rarity}</span>
      </div>
    </div>
  )
}
