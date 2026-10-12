import { motion } from 'framer-motion'
import { useTranslation } from 'react-i18next'
import type { PitchAttribute } from '@/shared/api/types'
import styles from '../../pages/StadiumPage.module.css'

interface PitchSelectorPanelProps {
  repertoire: PitchAttribute[] | null | undefined
  selectedPitch: string
  onSelectPitch: (pitch: string) => void
  disabled?: boolean
}

export function PitchSelectorPanel({
  repertoire,
  selectedPitch,
  onSelectPitch,
  disabled = false,
}: PitchSelectorPanelProps) {
  const { t } = useTranslation()

  const pitches = (repertoire ?? [])
    .slice(0, 4)
    .map((p) => ({ type: p.pitch_type, velocity: p.velocity ?? 0 }))

  return (
    <div className={styles.pitchSelector}>
      <div
        className={`${styles.pitchSelectorGrid} grid grid-cols-2 ${
          disabled ? 'pointer-events-none opacity-50' : ''
        }`}
      >
        {pitches.map((pitch) => {
          const isSelected = selectedPitch === pitch.type
          return (
            <motion.button
              key={pitch.type}
              type="button"
              disabled={disabled}
              aria-pressed={isSelected}
              aria-label={`${pitch.type}${pitch.velocity > 0 ? ` ${pitch.velocity} MPH` : ''}`}
              onClick={() => onSelectPitch(pitch.type)}
              className={`${styles.pitchOption} ${isSelected ? styles.pitchOptionSelected : ''}`}
              whileHover={{ scale: 1.04 }}
              whileTap={{ scale: 0.95 }}
            >
              <span
                className={styles.pitchOptionType}
              >
                {pitch.type}
              </span>
              <span
                className={styles.pitchOptionVelocity}
              >
                {pitch.velocity > 0 ? `${pitch.velocity} MPH` : '–'}
              </span>
            </motion.button>
          )
        })}
        {pitches.length === 0 && (
          <div className={styles.pitchSelectorEmpty}>
            {t('game.no_pitches') || 'Sin lanzamientos'}
          </div>
        )}
      </div>
    </div>
  )
}
