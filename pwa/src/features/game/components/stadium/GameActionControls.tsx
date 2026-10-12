import { motion } from 'framer-motion'
import styles from '../../pages/StadiumPage.module.css'

interface TacticalCardsAreaProps {
  hand: string[]
  selectedTacticalId: string | null
  disabled: boolean
  onSelect: (id: string) => void
}

export function TacticalCardsArea({
  hand,
  selectedTacticalId,
  disabled,
  onSelect,
}: TacticalCardsAreaProps) {
  const slots: Array<string | null> = hand.length > 0 ? hand : new Array(3).fill(null)
  return (
    <div className={styles.tacticalHand}>
      {slots.map((id, index) => {
        const isSelected = id != null && selectedTacticalId === id
        return (
          <motion.button
            key={id != null ? `${id}-${index}` : `empty-${index}`}
            type="button"
            disabled={disabled || id == null}
            aria-pressed={id != null ? isSelected : undefined}
            onClick={() => id != null && onSelect(id)}
            whileHover={id == null ? undefined : { scale: 1.04, y: -2 }}
            whileTap={id == null ? undefined : { scale: 0.96 }}
            className={`${styles.tacticalCard} ${id == null ? styles.tacticalCardEmpty : ''} ${isSelected ? styles.tacticalCardSelected : ''}`}
          >
            {id != null && (
              <>
                <span className={styles.tacticalIcon}>🃏</span>
                <span className={styles.tacticalLabel}>
                  {id}
                </span>
                <span className={styles.tacticalKind}>
                  táctica
                </span>
              </>
            )}
          </motion.button>
        )
      })}
    </div>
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
      <button
        type="button"
        onClick={onClick}
        className={styles.primaryAction}
      >
        <span className={styles.primaryActionLabel}>{label}</span>
      </button>
    </motion.div>
  )
}
