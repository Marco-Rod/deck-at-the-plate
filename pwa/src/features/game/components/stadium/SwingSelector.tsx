import { useTranslation } from 'react-i18next'
import type { SwingType } from '@/shared/api/types'
import styles from '../../pages/StadiumPage.module.css'

export type SelectableSwing = Exclude<SwingType, 'BUNT'>

interface SwingSelectorProps {
  selected: SelectableSwing
  disabled: boolean
  onSelect: (swing: SelectableSwing) => void
}

const SWINGS: ReadonlyArray<{ type: SelectableSwing; labelKey: string; hintKey: string }> = [
  { type: 'NORMAL', labelKey: 'game.swing_normal', hintKey: 'game.la_picho' },
  { type: 'POWER', labelKey: 'game.swing_power', hintKey: 'game.swing_power_hint' },
  { type: 'TAKE', labelKey: 'game.swing_take', hintKey: 'game.swing_take_hint' },
]

export function SwingSelector({ selected, disabled, onSelect }: SwingSelectorProps) {
  const { t } = useTranslation()
  const hintKey = SWINGS.find((swing) => swing.type === selected)?.hintKey ?? 'game.la_picho'

  return (
    <div role="group" aria-label={t('game.swing_group')} className={styles.swingSelector}>
      <div className={styles.swingOptions}>
        {SWINGS.map(({ type, labelKey }) => (
          <button
            key={type}
            type="button"
            disabled={disabled}
            aria-pressed={type === selected}
            onClick={() => onSelect(type)}
            className={`${styles.swingOption} ${type === selected ? styles.swingOptionSelected : ''}`}
          >
            {t(labelKey)}
          </button>
        ))}
      </div>
      <p className={styles.swingHint} aria-live="polite">
        {t(hintKey)}
      </p>
    </div>
  )
}
