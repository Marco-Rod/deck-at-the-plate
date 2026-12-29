import { motion } from 'framer-motion'
import { useTranslation } from 'react-i18next'
import type { PlayerRole, TacticCardInfo } from '@/shared/api/types'
import styles from '../../pages/StadiumPage.module.css'

interface TacticalCardsAreaProps {
  hand: string[]
  cards: Record<string, TacticCardInfo>
  role: PlayerRole
  /** Carta ya activada en este turno al bate: sólo se permite una. */
  activeTacticId: string | null
  selectedTacticalId: string | null
  disabled: boolean
  onSelect: (id: string | null) => void
}

export function TacticalCardsArea({
  hand,
  cards,
  role,
  activeTacticId,
  selectedTacticalId,
  disabled,
  onSelect,
}: TacticalCardsAreaProps) {
  const { t } = useTranslation()
  const slots: Array<string | null> = hand.length > 0 ? hand : new Array(3).fill(null)
  // El mazo repite cartas: sólo se resalta la primera copia.
  const selectedIndex = selectedTacticalId == null ? -1 : slots.indexOf(selectedTacticalId)
  const shownId = activeTacticId ?? selectedTacticalId
  const shownCard = shownId != null ? cards[shownId] : undefined
  const hasUsable = hand.some((id) => cards[id] == null || cards[id].target_role === role)
  const hint = !shownCard
    ? t(hasUsable ? 'game.tactic_hint' : 'game.tactic_none')
    : activeTacticId != null
      ? t('game.tactic_active', { name: shownCard.name })
      : shownCard.description
  return (
    <>
      <div className={styles.tacticalHand}>
        {slots.map((id, index) => {
          const card = id != null ? cards[id] : undefined
          const isSelected = index === selectedIndex
          const isDisabled =
            disabled ||
            id == null ||
            activeTacticId != null ||
            (card != null && card.target_role !== role)
          return (
            <motion.button
              key={id != null ? `${id}-${index}` : `empty-${index}`}
              type="button"
              disabled={isDisabled}
              aria-pressed={id != null ? isSelected : undefined}
              title={card?.description ?? undefined}
              onClick={() => onSelect(selectedTacticalId === id ? null : id)}
              whileHover={isDisabled ? undefined : { scale: 1.04, y: -2 }}
              whileTap={isDisabled ? undefined : { scale: 0.96 }}
              className={`${styles.tacticalCard} ${id == null ? styles.tacticalCardEmpty : ''} ${isSelected ? styles.tacticalCardSelected : ''}`}
            >
              {id != null && (
                <>
                  <span className={styles.tacticalIcon}>🃏</span>
                  <span className={styles.tacticalLabel}>{card?.name ?? id}</span>
                  <span className={styles.tacticalKind}>
                    {card?.description ?? t('game.tactic_card')}
                  </span>
                </>
              )}
            </motion.button>
          )
        })}
      </div>
      {/* En pantallas chicas la carta sólo muestra el nombre; el efecto va aquí. */}
      <p className={styles.tacticalHint} aria-live="polite">
        {hint}
      </p>
    </>
  )
}

export function LanzarButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.3, delay: 0.65 }}
      className="flex flex-col items-center gap-2 lg:gap-1"
    >
      <button type="button" onClick={onClick} className={styles.primaryAction}>
        <span className={styles.primaryActionLabel}>{label}</span>
      </button>
    </motion.div>
  )
}
